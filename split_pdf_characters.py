import argparse
import os
import re
import sys
from pypdf import PdfReader, PdfWriter
from tqdm import tqdm  # <-- Added for progress bar

def sanitize_filename(name):
    """Removes invalid characters to safely use titles as filenames."""
    if not name:
        return "Untitled"
    safe_name = re.sub(r'[\\/*?:"<>|]', "", str(name))
    return safe_name.strip()[:60]

def parse_outline(outline_items, reader, level=1):
    """Recursively parses the PDF outline into a structured dictionary/tree."""
    nodes =[]
    i = 0
    while i < len(outline_items):
        item = outline_items[i]
        
        # If it's a list, it represents the children of the previous bookmark
        if isinstance(item, list):
            if len(nodes) > 0:
                nodes[-1]['children'] = parse_outline(item, reader, level + 1)
        else:
            try:
                title = item.title
                page_num = reader.get_destination_page_number(item)
                
                # Only include valid internal pages
                if page_num is not None and page_num >= 0:
                    nodes.append({
                        'title': title if title else "Untitled",
                        'page': page_num,
                        'level': level,
                        'children':[]
                    })
            except Exception:
                pass
        i += 1
    return nodes

def print_tree(nodes, prefix="", max_items=10):
    """Prints the hierarchy as a tree, omitting excess leaves to avoid terminal spam."""
    total_nodes = len(nodes)
    
    for i, node in enumerate(nodes):
        # Truncation logic: if there are many items, show first few and last few
        if total_nodes > max_items and 4 <= i < total_nodes - 2:
            if i == 4:
                print(prefix + f"├── ...[{total_nodes - 6} more items omitted for readability]")
            continue
            
        is_last = (i == total_nodes - 1)
        connector = "└── " if is_last else "├── "
        
        # Print current node
        print(f"{prefix}{connector}[Level {node['level']}] {node['title']} (Page {node['page'] + 1})")
        
        # Recursively print children
        if node['children']:
            child_prefix = prefix + ("    " if is_last else "│   ")
            print_tree(node['children'], child_prefix, max_items)

def get_max_level(nodes):
    """Finds the deepest level present in the tree."""
    if not nodes:
        return 0
    max_lvl = max(n['level'] for n in nodes)
    for n in nodes:
        if n['children']:
            max_lvl = max(max_lvl, get_max_level(n['children']))
    return max_lvl

def get_split_points(nodes, target_level):
    """Extracts all bookmarks up to the target hierarchy level."""
    points =[]
    for node in nodes:
        # If the node's level is less than or equal to the target, it's a split point
        if node['level'] <= target_level:
            points.append(node)
        
        # Always traverse children because a valid split point might be nested
        if node['children']:
            points.extend(get_split_points(node['children'], target_level))
    return points

def split_pdf(input_pdf, split_points, output_dir):
    """Splits the PDF based on the calculated split points without altering pages."""
    reader = PdfReader(input_pdf)
    total_pages = len(reader.pages)
    
    # Sort points by page number
    sorted_points = sorted(split_points, key=lambda x: x['page'])
    
    # Deduplicate pages (If multiple bookmarks start on the same page, keep the highest-level one)
    unique_points = {}
    for pt in sorted_points:
        if pt['page'] not in unique_points:
            unique_points[pt['page']] = pt
            
    final_points = [unique_points[p] for p in sorted(unique_points.keys())]
    
    # If the first bookmark doesn't start on page 0, capture the front matter
    if final_points and final_points[0]['page'] > 0:
        final_points.insert(0, {'title': 'Front_Matter', 'page': 0, 'level': 0})
        
    os.makedirs(output_dir, exist_ok=True)
    print(f"\nPreparing to split PDF into {len(final_points)} chunks...")
    
    # Initialize the progress bar
    pbar = tqdm(final_points, desc="Splitting Progress", unit="chunk", leave=True)
    
    for i, pt in enumerate(pbar):
        start_page = pt["page"]
        
        # End page is the start of the next section, or the very end of the document
        if i + 1 < len(final_points):
            end_page = final_points[i+1]["page"]
        else:
            end_page = total_pages
            
        writer = PdfWriter()
        
        # ----------------------------------------------------------------------------------
        # FIX: Use fast bulk append rather than iterating and using add_page().
        # Setting import_outline=False prevents copying the massive outline tree to 
        # each small chunk, which is often the cause of extreme slowdowns in large PDFs.
        # ----------------------------------------------------------------------------------
        writer.append(reader, pages=(start_page, end_page), import_outline=False)
            
        if len(writer.pages) > 0:
            safe_title = sanitize_filename(pt["title"])
            out_filename = f"{i + 1:03d}_{safe_title}.pdf"
            
            # Update the progress bar to show which file is currently saving
            pbar.set_postfix_str(f"Saving: {out_filename}")
            
            out_filepath = os.path.join(output_dir, out_filename)
            
            with open(out_filepath, "wb") as f_out:
                writer.write(f_out)

    print(f"\nSuccess! All {len(final_points)} files saved to the '{output_dir}' directory.")
    
def main():
    parser = argparse.ArgumentParser(description="View PDF tree structure and split by level.")
    parser.add_argument("input_pdf", help="Path to the input PDF file")
    parser.add_argument("-d", "--outdir", default="split_pdfs", help="Directory to save the outputs")
    
    args = parser.parse_args()

    if not os.path.exists(args.input_pdf):
        print(f"Error: '{args.input_pdf}' does not exist.")
        sys.exit(1)

    print(f"Loading '{args.input_pdf}'...")
    reader = PdfReader(args.input_pdf)
    
    if not reader.outline:
        print("Error: No bookmarks/outline found in this PDF.")
        print("This document cannot be split by hierarchical structure.")
        sys.exit(1)

    # Parse and Print Tree
    tree_nodes = parse_outline(reader.outline, reader)
    if not tree_nodes:
        print("Could not extract valid pages from the PDF's outline.")
        sys.exit(1)
        
    print("\n--- PDF Hierarchical Structure ---")
    print_tree(tree_nodes)
    print("----------------------------------\n")
    
    max_lvl = get_max_level(tree_nodes)
    
    # Interactive Input
    while True:
        try:
            choice = input(f"Enter the level you want to split by (1 to {max_lvl}): ").strip()
            chosen_level = int(choice)
            if 1 <= chosen_level <= max_lvl:
                break
            else:
                print(f"Please enter a number between 1 and {max_lvl}.")
        except ValueError:
            print("Invalid input. Please enter an integer.")

    # Calculate and split
    split_points = get_split_points(tree_nodes, chosen_level)
    split_pdf(args.input_pdf, split_points, args.outdir)

if __name__ == "__main__":
    main()