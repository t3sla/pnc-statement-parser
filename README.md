# PNC Statement Parser

Parse PNC Bank statements into CSV files for financial tracking and tax preparation.

## Features

- **PDF Parser**: Extract transactions from PNC Virtual Wallet PDF statements
- **CSV Combiner**: Aggregate monthly CSV exports from traditional PNC accounts
- **Deduplication**: Automatically removes duplicate transactions
- **Year Filtering**: Extract only transactions from a specific year
- **Account Tracking**: Tag transactions with account names for multi-account tracking

## Requirements

- Python 3.10+
- pdfplumber

## Installation

```bash
# Clone the repository
git clone <repo-url>
cd pnc_virtual_wallet_parse

# Create virtual environment (recommended)
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

## Usage

### Parse PDF Statements (Virtual Wallet)

Download your monthly statements from PNC.com as PDFs and place them in a folder:

```bash
python pnc_statement_parser.py pdf ./statements/2024 --year 2024 --output transactions.csv
```

### Combine CSV Exports (Traditional Accounts)

Export monthly transaction CSVs from PNC.com and place them in a folder:

```bash
python pnc_statement_parser.py csv ./exports/2024 --year 2024 --output transactions.csv
```

### Options

| Option | Description |
|--------|-------------|
| `--year`, `-y` | Year to extract (required) |
| `--output`, `-o` | Output CSV file path (required) |
| `--account`, `-a` | Account name to tag transactions (optional) |

### Examples

```bash
# Parse Virtual Wallet statements with account name
python pnc_statement_parser.py pdf ./statements --year 2024 --account "Spend" --output spend_2024.csv

# Combine checking account CSVs
python pnc_statement_parser.py csv ./checking --year 2024 --account "Checking" --output checking_2024.csv
```

## Output Format

The output CSV contains the following columns:

| Column | Description |
|--------|-------------|
| date | Transaction date (YYYY-MM-DD) |
| amount | Transaction amount |
| description | Transaction description |
| category | Transaction category (from PNC statement) |
| account | Account name (if specified) |

## How to Get Your Statements

### Virtual Wallet (PDF)
1. Log in to PNC.com
2. Go to your Virtual Wallet account
3. Navigate to Statements
4. Download each monthly statement as PDF
5. Place all PDFs in a folder

### Traditional Accounts (CSV)
1. Log in to PNC.com
2. Go to your account
3. Select the date range for each month
4. Export as CSV
5. Place all CSVs in a folder

## Troubleshooting

**"No PDF files found"**: Ensure your PDFs have `.pdf` extension and are in the correct folder.

**"Could not find statement period"**: The PDF may have an unexpected format. Ensure it's an official PNC statement.

**Missing transactions**: Transactions are filtered by the specified year. Check that you're using the correct year flag.

## License

MIT
