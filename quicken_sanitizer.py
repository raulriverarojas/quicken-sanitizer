#!/usr/bin/env python3
"""
QFX/QBO File Sanitizer - Redacts sensitive information from transaction files
"""
import re
import sys
import argparse
from pathlib import Path
from typing import Callable


class QFXSanitizer:
    """Handles sanitization of QFX/QBO files by redacting sensitive information."""

    # Account identifiers — replace values in place (required for valid QFX imports)
    ACCOUNT_TAGS = ['ACCTID', 'BANKID', 'ACCID', 'USERKEY']

    # Other PII fields to redact with the same preserve-prefix rule
    SENSITIVE_TAGS = [
        'CHECKNUM', 'REFNUM', 'ADDRESS', 'CITY',
        'STATE', 'POSTALCODE', 'PHONE', 'EMAIL'
    ]

    # Must not be modified — required for import / deduplication / bank matching
    UNTOUCHED_TAGS = [
        'DTPOSTED', 'TRNAMT', 'FITID', 'NAME', 'MEMO', 'PAYEE', 'DESC', 'INTU.BID'
    ]

    # QuickBooks Web Connect identifiers; QBO mode zeros the first 12 digits only.
    QBO_PARTIAL_TAGS = ['ACCID', 'ACCTID', 'FITID']

    # QBO credentials; replace the entire value with zeros.
    QBO_ZERO_TAGS = ['USERKEY']

    PREFIX_LEN = 4
    FILL_CHAR = '0'
    QBO_DIGITS_TO_ZERO = 12

    def __init__(self, input_file: str, output_file: str, mode: str = 'qfx'):
        """Initialize with input and output file paths."""
        self.input_file = input_file
        self.output_file = output_file
        self.mode = mode

    @classmethod
    def redact_preserve_prefix(cls, text: str) -> str:
        """Keep the first N characters; replace the remainder with fill char."""
        if len(text) <= cls.PREFIX_LEN:
            return text
        return text[:cls.PREFIX_LEN] + cls.FILL_CHAR * (len(text) - cls.PREFIX_LEN)

    @classmethod
    def redact_qbo_identifier(cls, text: str) -> str:
        """Replace the first 12 digit characters with zeros."""
        digits_replaced = 0
        result = []

        for char in text:
            if char.isdigit() and digits_replaced < cls.QBO_DIGITS_TO_ZERO:
                result.append(cls.FILL_CHAR)
                digits_replaced += 1
            else:
                result.append(char)

        return ''.join(result)

    @classmethod
    def redact_all_with_zeros(cls, text: str) -> str:
        """Replace the full value with zeros, preserving length."""
        return cls.FILL_CHAR * len(text)

    def process_tag(self, line: str, tag: str, redact_func: Callable[[str], str]) -> str:
        """Process a single tag in a line (OFX SGML: value runs until the next tag)."""
        if f"<{tag}>" not in line.upper():
            return line

        # OFX SGML has no paired close tags — do not consume unrelated </...> markers.
        tag_pattern = rf'(<{re.escape(tag)}>)([^<\r\n]+)'

        def redact_tag_content(match):
            return match.group(1) + redact_func(match.group(2))

        return re.sub(tag_pattern, redact_tag_content, line, flags=re.IGNORECASE)

    def sanitize(self) -> None:
        """Main method to sanitize the transaction file."""
        print(f"Redacting {self.mode.upper()} file: {self.input_file} -> {self.output_file}")

        try:
            with open(self.input_file, 'r', encoding='utf-8', errors='replace') as infile:
                lines = infile.readlines()

            redacted_lines = []
            if self.mode == 'qbo':
                tag_redactors = [
                    (self.QBO_PARTIAL_TAGS, self.redact_qbo_identifier),
                    (self.QBO_ZERO_TAGS, self.redact_all_with_zeros),
                ]
            else:
                tag_redactors = [
                    (self.ACCOUNT_TAGS + self.SENSITIVE_TAGS, self.redact_preserve_prefix),
                ]

            for line in lines:
                processed_line = line

                for tags_to_redact, redact_func in tag_redactors:
                    for tag in tags_to_redact:
                        processed_line = self.process_tag(
                            processed_line, tag, redact_func
                        )

                redacted_lines.append(processed_line)

            with open(self.output_file, 'w', encoding='utf-8') as outfile:
                outfile.writelines(redacted_lines)

            print("Redaction complete.")

        except Exception as e:
            print(f"Error processing file: {e}")
            sys.exit(1)


def main():
    """Parse command line arguments and run the sanitizer."""
    parser = argparse.ArgumentParser(
        description='Redact sensitive information from QFX/QBO transaction files.'
    )
    parser.add_argument('input_file', help='Path to the input transaction file')
    parser.add_argument(
        '-o', '--output',
        help='Path to the output file (default: input_file_redacted with the same extension)'
    )
    parser.add_argument(
        '--qbo',
        action='store_true',
        help='Use QuickBooks Web Connect QBO sanitization'
    )
    args = parser.parse_args()

    input_file = args.input_file

    mode = 'qbo' if args.qbo else 'qfx'
    expected_extension = '.qbo' if args.qbo else '.qfx'

    if not input_file.lower().endswith(expected_extension):
        print(f"Error: Input file must be a {expected_extension.upper()} file")
        sys.exit(1)

    if args.output:
        output_file = args.output
    else:
        input_path = Path(input_file)
        output_file = str(input_path.with_name(f"{input_path.stem}_redacted{input_path.suffix}"))

    sanitizer = QFXSanitizer(input_file, output_file, mode)
    sanitizer.sanitize()


if __name__ == "__main__":
    main()
