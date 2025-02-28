#!/usr/bin/env python3
"""
QFX File Sanitizer - Redacts sensitive information from Quicken QFX transaction files
"""
import re
import sys
import argparse
from pathlib import Path
from typing import List, Callable, Optional


class QFXSanitizer:
    """Handles sanitization of QFX (Quicken) files by redacting sensitive information."""
    
    # Tags that should be completely removed
    DELETE_TAGS = ['ACCTID', 'ACCTFROM', 'ACCID', 'CCACCTFROM', 'USERKEY', 'INTU.BID']
    
    # Tags that contain sensitive information that should be redacted
    SENSITIVE_TAGS = [
        'NAME', 'MEMO', 'PAYEE', 'DESC',
        'CHECKNUM', 'REFNUM', 'ADDRESS', 'CITY', 
        'STATE', 'POSTALCODE', 'PHONE', 'EMAIL'
    ]
    
    # Tags that should not be redacted
    EXCLUDED_TAGS = ['DTPOSTED', 'TRNAMT']
    
    def __init__(self, input_file: str, output_file: str):
        """Initialize with input and output file paths."""
        self.input_file = input_file
        self.output_file = output_file
    
    @staticmethod
    def redact_credit_card(text: str) -> str:
        """Redact credit card numbers to XXXX-XXXX-XXXX-XXXX format."""
        # Match patterns like: 1234-5678-9012-3456 or 1234567890123456
        cc_pattern = r'\b(?:\d{4}[-\s]?){3}\d{4}\b|\b\d{16}\b'
        return re.sub(cc_pattern, 'XXXX-XXXX-XXXX-XXXX', text)
    
    @staticmethod
    def redact_names(text: str) -> str:
        """Redact names of individuals and businesses."""
        # Redact capitalized words that might be names
        name_pattern = r'\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b'
        result = re.sub(name_pattern, '[REDACTED_NAME]', text)
        
        # Replace consecutive numbers with Xs
        numbers_pattern = r'\d+'
        result = re.sub(numbers_pattern, lambda m: 'X' * len(m.group(0)), result)
        
        return result
    
    @staticmethod
    def redact_addresses(text: str) -> str:
        """Redact addresses and locations."""
        # Match common address patterns
        address_patterns = [
            # Street addresses: 123 Main St, 456 Elm Avenue, etc.
            r'\b\d+\s+[A-Za-z]+(?:\s+[A-Za-z]+)*(?:\s+(?:St|Street|Ave|Avenue|Rd|Road|Blvd|Boulevard|Dr|Drive|Ln|Lane|Way|Pl|Place|Ct|Court)\.?)?\b',
            # Cities and states: New York, NY or Chicago, Illinois
            r'\b[A-Za-z\s]+,\s+(?:[A-Z]{2}|[A-Za-z\s]+)\b',
            # ZIP codes: 12345 or 12345-6789
            r'\b\d{5}(?:-\d{4})?\b'
        ]
        
        result = text
        for pattern in address_patterns:
            result = re.sub(pattern, '[REDACTED_ADDRESS]', result)
        return result
    
    @staticmethod
    def redact_emails(text: str) -> str:
        """Redact email addresses."""
        email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        return re.sub(email_pattern, '[REDACTED_EMAIL]', text)
    
    @staticmethod
    def redact_phone_numbers(text: str) -> str:
        """Redact phone numbers."""
        # Match various phone number formats
        phone_patterns = [
            r'\b\d{3}-\d{3}-\d{4}\b',  # 123-456-7890
            r'\b\(\d{3}\)\s*\d{3}-\d{4}\b',  # (123) 456-7890
            r'\b\d{3}\.\d{3}\.\d{4}\b',  # 123.456.7890
            r'\b\+\d{1,3}\s\d{3}\s\d{3}\s\d{4}\b'  # +1 123 456 7890
        ]
        
        result = text
        for pattern in phone_patterns:
            result = re.sub(pattern, '[REDACTED_PHONE]', result)
        return result
    
    def redact_line(self, line: str) -> str:
        """Apply all redaction functions to a single line."""
        redactors = [
            self.redact_credit_card,
            self.redact_names,
            self.redact_addresses,
            self.redact_emails,
            self.redact_phone_numbers
        ]
        
        result = line
        for redact_func in redactors:
            result = redact_func(result)
        return result
    
    def redact_fitid(self, line: str) -> str:
        """Special handling for FITID - replace first 16 digits with zeros."""
        if "<FITID>" not in line.upper():
            return line
        
        def replace_fitid_digits(match):
            fitid_value = match.group(1)
            digits_replaced = 0
            result = ""
            
            for char in fitid_value:
                if char.isdigit() and digits_replaced < 16:
                    result += "0"
                    digits_replaced += 1
                else:
                    result += char
            
            return f"<FITID>{result}"
        
        # Process FITID tag - assume it is at most one per line
        # Format: <FITID>value - rest of line is ignored
        fitid_pattern = r'<FITID>([^<\n]+)'
        return re.sub(fitid_pattern, replace_fitid_digits, line, flags=re.IGNORECASE)
    
    def process_tag(self, line: str, tag: str, redact_func: Callable) -> str:
        """Process a single tag in a line (content only extends to end of line)."""
        if f"<{tag}>" not in line.upper():
            return line
        
        # Extract tag content up to the closing tag or end of line
        # Format: <TAG>content</TAG> or <TAG>content
        tag_pattern = f'<{tag}>([^<\n]+)(?:</[^>]*>)?'
        
        def redact_tag_content(match):
            content = match.group(1)
            redacted = redact_func(content)
            
            # If we have a closing tag, preserve it
            if match.group(0).endswith(f"</{tag}>"):
                return f"<{tag}>{redacted}</{tag}>"
            return f"<{tag}>{redacted}"
        
        return re.sub(tag_pattern, redact_tag_content, line, flags=re.IGNORECASE)
    
    def sanitize(self) -> None:
        """Main method to sanitize the QFX file."""
        print(f"Redacting QFX file: {self.input_file} -> {self.output_file}")
        
        try:
            # Read the file line by line
            with open(self.input_file, 'r', encoding='utf-8', errors='replace') as infile:
                lines = infile.readlines()
            
            redacted_lines = []
            
            for line in lines:
                # Check if line should be completely deleted
                if any(f"<{tag}>" in line.upper() for tag in self.DELETE_TAGS):
                    continue
                
                processed_line = line
                
                # Always process FITID separately (since this has special handling)
                if "<FITID>" in processed_line.upper():
                    processed_line = self.redact_fitid(processed_line)
                
                # Process each sensitive tag
                for tag in self.SENSITIVE_TAGS:
                    # Skip processing if this is an excluded tag
                    if any(f"<{excluded}>" in processed_line.upper() for excluded in self.EXCLUDED_TAGS):
                        continue
                        
                    # Process the tag with appropriate redaction function
                    if tag == 'NAME':
                        processed_line = self.process_tag(processed_line, tag, self.redact_names)
                    else:
                        processed_line = self.process_tag(processed_line, tag, self.redact_line)
                
                redacted_lines.append(processed_line)
            
            # Write the redacted content to the output file
            with open(self.output_file, 'w', encoding='utf-8') as outfile:
                outfile.writelines(redacted_lines)
            
            print("Redaction complete.")
            
        except Exception as e:
            print(f"Error processing file: {e}")
            sys.exit(1)


def main():
    """Parse command line arguments and run the sanitizer."""
    parser = argparse.ArgumentParser(
        description='Redact sensitive information from Quicken QFX transaction history files.'
    )
    parser.add_argument('input_file', help='Path to the input QFX file')
    parser.add_argument(
        '-o', '--output',
        help='Path to the output file (default: input_file_redacted.qfx)'
    )
    args = parser.parse_args()
    
    input_file = args.input_file
    
    # Check if the input file is a QFX file
    if not input_file.lower().endswith('.qfx'):
        print("Error: Input file must be a QFX file (.qfx extension)")
        sys.exit(1)
    
    # Create default output filename if not specified
    if args.output:
        output_file = args.output
    else:
        input_path = Path(input_file)
        output_file = str(input_path.with_name(f"{input_path.stem}_redacted{input_path.suffix}"))
    
    # Run the sanitizer
    sanitizer = QFXSanitizer(input_file, output_file)
    sanitizer.sanitize()


if __name__ == "__main__":
    main()
