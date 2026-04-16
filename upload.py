import requests 

def upload_file_cli(file_path, target_url, form_field_name):
    try:
        with open(file_path, 'rb') as f:
            files = {
                form_field_name: (file_path, f)
            }
            response = requests.post(target_url, files=files, timeout=10)

            if response.ok:
                print("Upload complete")
            else:
                print(f"Error: {response.status_code} - {response.text}")

    except FileNotFoundError:
        print("File not found!")
    except Exception as e:
        print(f"Unexpected error: {e}")