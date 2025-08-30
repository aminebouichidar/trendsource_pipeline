import os
import json

def debug_directory_structure(base_path="."):
    """Debug function to see what files exist"""
    print(f"🔍 Debugging directory structure from: {os.path.abspath(base_path)}")
    print("="*60)
    
    json_files_found = []
    
    for root, dirs, files in os.walk(base_path):
        level = root.replace(base_path, '').count(os.sep)
        indent = ' ' * 2 * level
        print(f"{indent}{os.path.basename(root)}/")
        
        subindent = ' ' * 2 * (level + 1)
        for file in files:
            print(f"{subindent}{file}")
            if file.endswith('.json'):
                full_path = os.path.join(root, file)
                json_files_found.append(full_path)
                
                # Try to load and peek at the file structure
                try:
                    with open(full_path, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        if isinstance(data, list):
                            print(f"{subindent}  📝 Array with {len(data)} items")
                            if data:
                                sample_keys = list(data[0].keys()) if isinstance(data[0], dict) else []
                                print(f"{subindent}  🔑 Sample keys: {sample_keys[:5]}...")
                        elif isinstance(data, dict):
                            print(f"{subindent}  📝 Object with keys: {list(data.keys())[:5]}...")
                        else:
                            print(f"{subindent}  📝 Type: {type(data)}")
                except Exception as e:
                    print(f"{subindent}  ❌ Error reading: {str(e)[:50]}...")
    
    print(f"\n📊 Summary: Found {len(json_files_found)} JSON files")
    for f in json_files_found:
        print(f"  - {f}")
    
    return json_files_found

if __name__ == "__main__":
    # Check current directory
    debug_directory_structure(".")
    
    # Also check if gitData exists
    if os.path.exists("gitData"):
        print("\n" + "="*60)
        print("🔍 Checking gitData directory specifically:")
        debug_directory_structure("gitData")