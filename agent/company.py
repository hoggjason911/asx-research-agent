"""Saying exactly which company to research. The same code can mean different companies on different exchanges."""
import csv
import re
from dataclasses import dataclass
from pathlib import Path

# Add a line here to cover another exchange.
EXCHANGES = {
    "ASX": "Australian Securities Exchange",
    "NZX": "New Zealand's Exchange",
    "NYSE": "New York Stock Exchange",
    "NASDAQ": "Nasdaq, United States",
    "TSX": "Toronto Stock Exchange",
    "LSE": "London Stock Exchange",
    "EPA": "Euronext Paris",
    "AMS": "Euronext Amsterdam",
    "XETRA": "Xetra, Germany",
    "SIX": "SIX Swiss Exchange",
    "JSE": "Johannesburg Stock Exchange",
    "TSE": "Tokyo Stock Exchange",
    "HKEX": "Hong Kong Stock Exchange",
    "KRX": "Korea Exchange",
    "NSE": "National Stock Exchange of India",
}


@dataclass(frozen=True)
class Company:
    exchange: str
    code: str
    name: str = ""

    def __post_init__(self):
        if self.exchange not in EXCHANGES:
            raise ValueError(f"I don't know the exchange {self.exchange!r}. Use one of {', '.join(EXCHANGES)}, "
                             "or add it to EXCHANGES in agent/company.py.")
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9.\-]{0,11}", self.code):
            raise ValueError(f"{self.code!r} doesn't look like a company code.")

    def __str__(self):
        return f"{self.exchange}: {self.code}"

    @property
    def filename(self) -> str:
        return f"{self.exchange}-{self.code}"

    def described(self) -> str:
        """How the agent is told which company to research."""
        name = f"{self.name}, " if self.name else ""
        return (f"Company: {name}code {self.code} on the {self.exchange} ({EXCHANGES[self.exchange]}). "
                "The same code can mean another company on another exchange, so check that each source is about this one.")


def read_code(text: str, name: str = "") -> Company:
    """'BHP' means the ASX. Anywhere else needs the exchange first, such as 'NASDAQ:AAPL'."""
    exchange, colon, code = text.strip().upper().partition(":")
    if not colon:
        exchange, code = "ASX", exchange.removesuffix(".AX")
    return Company(exchange.strip(), code.strip(), name.strip())


def read_list(path: Path) -> list[Company]:
    """Read a CSV file with exchange, code and name columns."""
    with path.open(encoding="utf-8-sig", newline="") as file:
        rows = [row for row in csv.DictReader(file) if any(row.values())]
    companies = []
    for line, row in enumerate(rows, 2):
        try:
            companies.append(read_code(f"{row['exchange']}:{row['code']}", row["name"] or ""))
        except KeyError as error:
            raise ValueError(f"{path.name} needs a column called {error}.") from error
        except ValueError as error:
            raise ValueError(f"{path.name}, line {line}: {error}") from error
    return list(dict.fromkeys(companies))
