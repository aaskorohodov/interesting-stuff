import os
import yaml
import glob

from pprint import pprint
from collections import defaultdict


def parse_claim_files(folder_path):
    # Use a defaultdict to automatically group coordinates by owner
    owner_data = defaultdict(list)

    # Find all .yml files in the specified directory
    search_path = os.path.join(folder_path, "*.yml")
    file_paths = glob.glob(search_path)

    if not file_paths:
        print(f"No .yml files found in '{folder_path}'")
        return

    for path in file_paths:
        try:
            with open(path, "r", encoding="utf-8") as file:
                # Parse the YAML content
                data = yaml.safe_load(file)

                # Safeguard in case a file is empty or malformed
                if not data:
                    continue

                owner = data.get("Owner")
                lesser_corner = data.get("Lesser Boundary Corner")

                # Only track if both Owner and Lesser Boundary Corner exist
                if owner and lesser_corner:
                    owner_data[owner].append(lesser_corner)

        except Exception as e:
            print(f"Error reading file {path}: {e}")

    # Sort the owners by the number of files they have (descending order)
    # len(x[1]) gets the count of corners (files) associated with that owner
    sorted_owners = sorted(
        owner_data.items(), key=lambda x: len(x[1]), reverse=True
    )

    # Reconstruct a standard dictionary from the sorted data
    sorted_dict = {}
    for owner, corners in sorted_owners:
        claims = []
        for c in corners:
            height = c.split(';')[2]
            c = c.replace(';', ' ').replace(height, '200')
            claims.append(c)
        sorted_dict[owner] = {
            "Total Claims": len(corners),
            "Lesser Boundary Corners": claims,
        }

    return sorted_dict


if __name__ == "__main__":
    # Replace with the actual path to your folder containing the .yml files
    # Use '.' if the script is in the same folder as the files
    folder_directory = r"C:\Users\DY\Downloads\ClaimData"

    result = parse_claim_files(folder_directory)

    if result:
        print("\n--- Processed & Sorted Claim Data ---\n")
        for player_id, data in result.items():
            print()
            print(f'Claims: {data.get("Total Claims")}')
            for el in data['Lesser Boundary Corners']:
                print(f'     {el}')
            # print(player_id, data)
        # pprint(result, sort_dicts=False)
