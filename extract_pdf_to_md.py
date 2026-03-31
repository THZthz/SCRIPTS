import os
import re
import fitz  # PyMuPDF
import pymupdf4llm
from pathlib import Path
from typing import Optional

# ==========================================
# CONFIGURATION
# ==========================================
OUTPUT_DIR = "output_markdown"
EXTRACT_IMAGES = True  # Set to False if you only want text

# Regex patterns generalized for standard technical documentation
# Matches "CHAPTER 1", "APPENDIX A", etc.
RE_CHAPTER = re.compile(r'^(CHAPTER|APPENDIX)\s+[A-Z0-9]+', re.IGNORECASE)
# Matches "1.2 Title"
RE_H2 = re.compile(r'^(\d+\.\d+)\s+([A-Z].*)')
# Matches "1.2.3 Title"
RE_H3 = re.compile(r'^(\d+\.\d+\.\d+)\s+([A-Z].*)')
# Matches "1.2.3.4 Title"
RE_H4 = re.compile(r'^(\d+\.\d+\.\d+\.\d+)\s+([A-Z].*)')
# Matches typical technical footers/headers (e.g., "Vol. 3D 42-1" or "42-2 Vol. 3D")
RE_FOOTER = re.compile(r'^(Vol\..*\d+-\d+|\d+-\d+.*Vol\..*|ENCLAVE CODE DEBUG.*)$', re.IGNORECASE)

def process_with_pymupdf4llm(pdf_path, out_md_path, image_dir):
    """
    MODE 1: Smart extraction. Uses font sizes, weights, and layout 
    to automatically generate Markdown, and extracts figures/diagrams.
    """
    if EXTRACT_IMAGES:
        # Create a specific folder for this PDF's images
        image_dir.mkdir(parents=True, exist_ok=True)
        md_text = pymupdf4llm.to_markdown(
            str(pdf_path), 
            write_images=True, 
            image_path=str(image_dir)
        )
    else:
        md_text = pymupdf4llm.to_markdown(str(pdf_path))
    
    out_md_path.write_bytes(md_text.encode('utf-8'))

def process_with_custom_regex(pdf_path, out_md_path):
    """
    MODE 2: Regex extraction. Best for purely text-based extraction 
    where you want strict control over H1/H2/H3 mapping based on section numbers.
    """
    doc = fitz.open(pdf_path)
    md_lines =[]

    for page in doc:
        text = page.get_text("text")
        
        for line in text.split('\n'):
            line = line.strip()
            if not line:
                continue
            
            # 1. Skip headers/footers
            if RE_FOOTER.match(line):
                continue
                
            # 2. Map Headings
            if RE_CHAPTER.match(line):
                md_lines.append(f"\n# {line}\n")
            elif RE_H4.match(line):
                md_lines.append(f"\n#### {line}\n")
            elif RE_H3.match(line):
                md_lines.append(f"\n### {line}\n")
            elif RE_H2.match(line):
                md_lines.append(f"\n## {line}\n")
            
            # 3. Map Figures/Tables
            elif line.startswith("Figure ") or line.startswith("Table "):
                md_lines.append(f"\n**{line}**\n")
            
            # 4. Map Bullet Points
            elif line.startswith("•") or line.startswith("- "):
                clean_bullet = line.lstrip("•- ")
                md_lines.append(f"- {clean_bullet}")
            
            # 5. Normal Text
            else:
                md_lines.append(line)

    # Write to file
    out_md_path.write_text("\n".join(md_lines), encoding="utf-8")


def process_single_pdf(pdf_path: str, mode: str = "auto", output_dir: Optional[str] = None):
    """
    Process a single PDF file to Markdown.
    
    Args:
        pdf_path: Path to the PDF file to process
        mode: Processing mode - "auto" (pymupdf4llm) or "regex" (custom regex)
        output_dir: Optional custom output directory (defaults to OUTPUT_DIR)
    """
    pdf_file = Path(pdf_path)
    
    if not pdf_file.exists():
        print(f"Error: PDF file not found at '{pdf_path}'")
        return
    
    if not pdf_file.is_file():
        print(f"Error: '{pdf_path}' is not a file")
        return
    
    # Set output directory
    if output_dir:
        out_path = Path(output_dir)
    else:
        out_path = Path(OUTPUT_DIR)
    
    # Create output directory if it doesn't exist
    out_path.mkdir(exist_ok=True)
    
    print(f"Processing: {pdf_file.name}")
    md_filename = pdf_file.stem + ".md"
    out_md_path = out_path / md_filename
    image_dir = out_path / "images" / pdf_file.stem

    try:
        if mode.lower() == "auto":
            # Use pymupdf4llm (Recommended)
            process_with_pymupdf4llm(pdf_file, out_md_path, image_dir)
        elif mode.lower() == "regex":
            # Use custom regex processing
            process_with_custom_regex(pdf_file, out_md_path)
        else:
            print(f"Error: Unknown mode '{mode}'. Use 'auto' or 'regex'")
            return
        
        print(f"  -> Saved to {out_md_path}")
        if EXTRACT_IMAGES and mode.lower() == "auto":
            print(f"  -> Images saved to {image_dir}")
        
    except Exception as e:
        print(f"  -> ERROR processing {pdf_file.name}: {e}")

# Example usage function for direct script execution
def main():
    """
    Example usage for command-line invocation.
    Process a single PDF file specified via command line.
    """
    import sys
    import argparse
    
    parser = argparse.ArgumentParser(description="Convert a single PDF to Markdown")
    parser.add_argument("pdf_file", help="Path to the PDF file to process")
    parser.add_argument("--mode", choices=["auto", "regex"], default="auto",
                       help="Processing mode: 'auto' (pymupdf4llm) or 'regex' (custom)")
    parser.add_argument("--output", "-o", help="Custom output directory")
    parser.add_argument("--no-images", action="store_true", 
                       help="Do not extract images (only applicable in 'auto' mode)")
    
    if len(sys.argv) == 1:
        # No arguments provided, show help
        parser.print_help()
        return
    
    args = parser.parse_args()
    
    # Update global config based on arguments
    if args.no_images:
        global EXTRACT_IMAGES
        EXTRACT_IMAGES = False
    
    # Process the single PDF
    process_single_pdf(args.pdf_file, args.mode, args.output)

if __name__ == "__main__":
    main()