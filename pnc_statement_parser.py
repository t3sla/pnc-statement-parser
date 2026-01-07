#!/usr/bin/env python3
"""
PNC Bank Statement Parser

Parses PNC Virtual Wallet PDF statements and traditional account CSV exports
into consolidated CSV files for financial tracking and tax preparation.
"""

import argparse
import csv
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

import pdfplumber


@dataclass
class Transaction:
    """Represents a single bank transaction."""
    date: datetime
    amount: float
    description: str
    category: str
    account: str = ""

    def to_dict(self) -> dict:
        return {
            "date": self.date.strftime("%Y-%m-%d"),
            "amount": self.amount,
            "description": self.description,
            "category": self.category,
            "account": self.account,
        }


@dataclass
class StatementPeriod:
    """Represents the date range of a statement."""
    start: datetime
    end: datetime


class PNCStatementParser:
    """Parser for PNC Virtual Wallet PDF statements."""

    # Categories that contain transaction data
    TRANSACTION_CATEGORIES = {
        "Deposits and Other Additions",
        "Checks and Substitute Checks",
        "Banking/Debit Card Withdrawals and Purchases",
        "Online and Electronic Banking Deductions",
    }

    # Patterns to filter out noise from descriptions
    BLOCKLIST_PATTERNS = [
        re.compile(r"There were \d+ other Banking"),
        re.compile(r"Machine/Debit Card deductions\n?"),
        re.compile(r"totaling"),
        re.compile(r"\d+\.\d\d\.\n?"),
    ]

    DATE_PATTERN = re.compile(r"^\d{2}/\d{2}")
    PERIOD_PATTERN = re.compile(r"(\d{2}/\d{2}/\d{4}) to (\d{2}/\d{2}/\d{4})")
    AMOUNT_PATTERN = re.compile(r"[\d,]+\.\d{2}")

    def __init__(self, year: int, account_name: str = ""):
        self.year = year
        self.account_name = account_name

    def parse_pdf(self, pdf_path: Path) -> list[Transaction]:
        """Parse a single PNC statement PDF and extract transactions."""
        transactions = []

        try:
            with pdfplumber.open(pdf_path) as pdf:
                full_text = "\n".join(
                    page.extract_text() or "" for page in pdf.pages
                )
        except Exception as e:
            print(f"Error reading {pdf_path}: {e}", file=sys.stderr)
            return transactions

        period = self._extract_period(full_text)
        if not period:
            print(f"Could not find statement period in {pdf_path}", file=sys.stderr)
            return transactions

        lines = full_text.split("\n")
        current_category = ""

        for line in lines:
            line = line.strip()
            if not line:
                continue

            # Check if this line starts a new category
            for cat in self.TRANSACTION_CATEGORIES:
                if line.startswith(cat):
                    current_category = cat
                    break

            # Skip if we're not in a transaction category
            if current_category not in self.TRANSACTION_CATEGORIES:
                continue

            # Check if line starts with a date
            if not self.DATE_PATTERN.match(line):
                continue

            transaction = self._parse_transaction_line(line, period, current_category)
            if transaction:
                transaction.account = self.account_name
                transactions.append(transaction)

        return transactions

    def _extract_period(self, text: str) -> Optional[StatementPeriod]:
        """Extract the statement period from the PDF text."""
        match = self.PERIOD_PATTERN.search(text)
        if not match:
            return None

        try:
            start = datetime.strptime(match.group(1), "%m/%d/%Y")
            end = datetime.strptime(match.group(2), "%m/%d/%Y")
            return StatementPeriod(start=start, end=end)
        except ValueError:
            return None

    def _parse_transaction_line(
        self, line: str, period: StatementPeriod, category: str
    ) -> Optional[Transaction]:
        """Parse a single transaction line."""
        # Clean the line
        cleaned = self._clean_text(line)

        # Extract date (MM/DD format at start)
        date_match = self.DATE_PATTERN.match(cleaned)
        if not date_match:
            return None

        date_str = date_match.group()
        try:
            month = int(date_str.split("/")[0])
            day = int(date_str.split("/")[1])
        except (ValueError, IndexError):
            return None

        # Determine year based on statement period
        if period.start.year == period.end.year:
            year = period.start.year
        else:
            # Handle year boundary (Dec-Jan statements)
            year = period.end.year if month == 1 else period.start.year

        try:
            date = datetime(year=year, month=month, day=day)
        except ValueError:
            return None

        # Filter by target year
        if date.year != self.year:
            return None

        # Extract amount - find all potential amounts and take the first valid one
        remaining = cleaned[date_match.end():].strip()
        amount_matches = list(self.AMOUNT_PATTERN.finditer(remaining))

        if not amount_matches:
            return None

        # Take the first amount found
        amount_match = amount_matches[0]
        try:
            amount = float(amount_match.group().replace(",", ""))
        except ValueError:
            return None

        # Extract description (everything between date and amount, plus after amount)
        before_amount = remaining[:amount_match.start()].strip()
        after_amount = remaining[amount_match.end():].strip()

        # Clean description
        description_parts = []
        for part in [before_amount, after_amount]:
            part = self._clean_description(part)
            if part:
                description_parts.append(part)

        description = " ".join(description_parts)

        return Transaction(
            date=date,
            amount=amount,
            description=description,
            category=category,
        )

    def _clean_text(self, text: str) -> str:
        """Remove dollar signs and normalize whitespace."""
        text = text.replace("$", "")
        text = re.sub(r"\s+", " ", text)
        return text.strip()

    def _clean_description(self, text: str) -> str:
        """Clean transaction description by removing blocklisted patterns."""
        for pattern in self.BLOCKLIST_PATTERNS:
            text = pattern.sub("", text)
        return text.strip()

    def parse_folder(self, folder_path: Path) -> list[Transaction]:
        """Parse all PDF statements in a folder."""
        transactions = []

        if not folder_path.exists():
            raise FileNotFoundError(f"Folder not found: {folder_path}")

        pdf_files = list(folder_path.glob("*.pdf")) + list(folder_path.glob("*.PDF"))

        if not pdf_files:
            print(f"No PDF files found in {folder_path}", file=sys.stderr)
            return transactions

        for pdf_file in sorted(pdf_files):
            print(f"Processing: {pdf_file.name}")
            transactions.extend(self.parse_pdf(pdf_file))

        # Sort by date and remove duplicates
        transactions.sort(key=lambda t: (t.date, t.amount, t.description))
        seen = set()
        unique_transactions = []
        for t in transactions:
            key = (t.date, t.amount, t.description)
            if key not in seen:
                seen.add(key)
                unique_transactions.append(t)

        return unique_transactions


class PNCCSVCombiner:
    """Combines monthly CSV exports from PNC traditional accounts."""

    def __init__(self, year: int, account_name: str = ""):
        self.year = year
        self.account_name = account_name

    def combine_folder(self, folder_path: Path) -> list[Transaction]:
        """Combine all CSV files in a folder."""
        transactions = []

        if not folder_path.exists():
            raise FileNotFoundError(f"Folder not found: {folder_path}")

        csv_files = list(folder_path.glob("*.csv")) + list(folder_path.glob("*.CSV"))

        if not csv_files:
            print(f"No CSV files found in {folder_path}", file=sys.stderr)
            return transactions

        for csv_file in sorted(csv_files):
            print(f"Processing: {csv_file.name}")
            transactions.extend(self._parse_csv(csv_file))

        # Filter by year, sort, and deduplicate
        transactions = [t for t in transactions if t.date.year == self.year]
        transactions.sort(key=lambda t: (t.date, t.amount, t.description))

        seen = set()
        unique_transactions = []
        for t in transactions:
            key = (t.date, t.amount, t.description)
            if key not in seen:
                seen.add(key)
                unique_transactions.append(t)

        return unique_transactions

    def _parse_csv(self, csv_path: Path) -> list[Transaction]:
        """Parse a single PNC CSV export."""
        transactions = []

        try:
            with open(csv_path, "r", encoding="utf-8") as f:
                # Skip the header row that PNC includes
                lines = f.readlines()
                if not lines:
                    return transactions

                # Find the actual data start (skip PNC's header line)
                start_idx = 0
                for i, line in enumerate(lines):
                    if line.strip() and not line.startswith('"Date"'):
                        # Check if this looks like a data row
                        if re.match(r'"\d{2}/\d{2}/\d{4}"', line.strip()):
                            start_idx = i
                            break
                        elif re.match(r'\d{2}/\d{2}/\d{4}', line.strip()):
                            start_idx = i
                            break

                data_lines = lines[start_idx:]
                if not data_lines:
                    return transactions

        except Exception as e:
            print(f"Error reading {csv_path}: {e}", file=sys.stderr)
            return transactions

        try:
            reader = csv.reader(data_lines)
            for row in reader:
                if len(row) < 3:
                    continue

                transaction = self._parse_row(row)
                if transaction:
                    transactions.append(transaction)

        except csv.Error as e:
            print(f"CSV parsing error in {csv_path}: {e}", file=sys.stderr)

        return transactions

    def _parse_row(self, row: list[str]) -> Optional[Transaction]:
        """Parse a single CSV row into a Transaction."""
        try:
            # PNC CSV format: Date, Amount, Description, ?, ?, Type
            date_str = row[0].strip().strip('"')
            amount_str = row[1].strip().strip('"').replace(",", "")
            description = row[2].strip().strip('"') if len(row) > 2 else ""
            tx_type = row[5].strip().strip('"') if len(row) > 5 else ""

            date = datetime.strptime(date_str, "%m/%d/%Y")
            amount = abs(float(amount_str))

            # Determine category based on transaction type
            category = "DEBIT" if tx_type.upper() == "DEBIT" else "CREDIT"

            return Transaction(
                date=date,
                amount=amount,
                description=description,
                category=category,
                account=self.account_name,
            )

        except (ValueError, IndexError) as e:
            return None


def write_transactions_to_csv(transactions: list[Transaction], output_path: Path) -> None:
    """Write transactions to a CSV file."""
    if not transactions:
        print("No transactions to write.", file=sys.stderr)
        return

    output_path.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = ["date", "amount", "description", "category", "account"]

    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for transaction in transactions:
            writer.writerow(transaction.to_dict())

    print(f"Wrote {len(transactions)} transactions to {output_path}")


def main():
    parser = argparse.ArgumentParser(
        description="Parse PNC bank statements to CSV",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Parse PDF statements from Virtual Wallet
  %(prog)s pdf ./statements/2024 --year 2024 --output transactions.csv

  # Combine CSV exports from traditional account
  %(prog)s csv ./exports/2024 --year 2024 --output transactions.csv

  # Specify account name for tracking
  %(prog)s pdf ./statements --year 2024 --account "Spend" --output spend.csv
        """,
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # PDF parser subcommand
    pdf_parser = subparsers.add_parser("pdf", help="Parse PDF statements (Virtual Wallet)")
    pdf_parser.add_argument("folder", type=Path, help="Folder containing PDF statements")
    pdf_parser.add_argument("--year", "-y", type=int, required=True, help="Year to extract")
    pdf_parser.add_argument("--output", "-o", type=Path, required=True, help="Output CSV file")
    pdf_parser.add_argument("--account", "-a", type=str, default="", help="Account name")

    # CSV combiner subcommand
    csv_parser = subparsers.add_parser("csv", help="Combine CSV exports (traditional accounts)")
    csv_parser.add_argument("folder", type=Path, help="Folder containing CSV exports")
    csv_parser.add_argument("--year", "-y", type=int, required=True, help="Year to extract")
    csv_parser.add_argument("--output", "-o", type=Path, required=True, help="Output CSV file")
    csv_parser.add_argument("--account", "-a", type=str, default="", help="Account name")

    args = parser.parse_args()

    try:
        if args.command == "pdf":
            parser_obj = PNCStatementParser(year=args.year, account_name=args.account)
            transactions = parser_obj.parse_folder(args.folder)
        elif args.command == "csv":
            combiner = PNCCSVCombiner(year=args.year, account_name=args.account)
            transactions = combiner.combine_folder(args.folder)
        else:
            parser.print_help()
            sys.exit(1)

        write_transactions_to_csv(transactions, args.output)

    except FileNotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        sys.exit(130)


if __name__ == "__main__":
    main()
