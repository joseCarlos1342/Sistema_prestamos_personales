
import os
import re

def main():
    print("Starting Frontend Audit...")
    static_dir = os.path.join(os.getcwd(), 'static')
    templates_dir = os.path.join(os.getcwd(), 'templates')

    # 1. Image Check
    print("\n--- Image Optimization Check ---")
    img_exts = {'.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp'}
    for root, _, files in os.walk(static_dir):
        for file in files:
            ext = os.path.splitext(file)[1].lower()
            if ext in img_exts:
                path = os.path.join(root, file)
                size_kb = os.path.getsize(path) / 1024
                if size_kb > 100:
                    print(f"WARNING: Large Image: {path} ({size_kb:.2f} KB)")
                else:
                    print(f"OK: {path} ({size_kb:.2f} KB)")

    # 2. Hardcoded Styles Check
    print("\n--- Hardcoded Styles Check (Templates) ---")
    for root, _, files in os.walk(templates_dir):
        for file in files:
            if file.endswith('.html'):
                path = os.path.join(root, file)
                with open(path, 'r', encoding='utf-8') as f:
                    content = f.read()
                    if 'style="' in content:
                        print(f"WARNING: Hardcoded style in {path}")
                        # Find line numbers
                        lines = content.split('\n')
                        for i, line in enumerate(lines):
                            if 'style="' in line:
                                print(f"  Line {i+1}: {line.strip()[:60]}...")

    # 3. Accessibility Check (Basic)
    print("\n--- Accessibility Check (Basic) ---")
    for root, _, files in os.walk(templates_dir):
        for file in files:
            if file.endswith('.html'):
                path = os.path.join(root, file)
                with open(path, 'r', encoding='utf-8') as f:
                    content = f.read()
                    # Check for img without alt
                    if re.search(r'<img(?!.*alt=)[^>]*>', content):
                        print(f"WARNING: <img> without alt attribute in {path}")

if __name__ == "__main__":
    main()
