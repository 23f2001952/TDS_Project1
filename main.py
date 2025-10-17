from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import os
from dotenv import load_dotenv
import base64
import requests

# Load environment variables from .env file
load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY")
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
AIPIPE_API_KEY = os.getenv("AIPIPE_API_KEY")
AIPIPE_BASE_URL = os.getenv("AIPIPE_BASE_URL")

app = FastAPI()

'''
Payload Example:
{
  // Student email ID
  "email": "student@example.com",
  // Student-provided secret
  "secret": "...",
  // A unique task ID.
  "task": "captcha-solver-...",
  // There will be multiple rounds per task. This is the round index
  "round": 1,
  // Pass this nonce back to the evaluation URL below
  "nonce": "ab12-...",
  // brief: mentions what the app needs to do
  "brief": "Create a captcha solver that handles ?url=https://.../image.png. Default to attached sample.",
  // checks: mention how it will be evaluated
  "checks": [
    "Repo has MIT license"
    "README.md is professional",
    "Page displays captcha URL passed at ?url=...",
    "Page displays solved captcha text within 15 seconds",
  ],
  // Send repo & commit details to the URL below
  "evaluation_url": "https://example.com/notify",
  // Attachments will be encoded as data URIs
  "attachments": [{ "name": "sample.png", "url": "data:image/png;base64,iVBORw..." }]
}
'''

# Configure CORS - Allow all origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins
    allow_credentials=True,
    allow_methods=["*"],  # Allow all methods
    allow_headers=["*"],  # Allow all headers
)

# Define the expected JSON structure
class RequestData(BaseModel):
    email: str
    secret: str
    task: str
    round: int
    nonce: str
    brief: str
    checks: list
    evaluation_url: str
    attachments: list = []

def create_github_repo(repo_name: str):
    # Placeholder function to create a GitHub repository
    repo_payload = {
        "name": repo_name,
        "private": False,
        "auto_init": True,
        "license_template": "mit"
    }

    repo_headers = {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github.v3+json"
    }
    response = requests.post(
        "https://api.github.com/user/repos",
        headers=repo_headers,
        json=repo_payload
    )

    if response.status_code == 201:
        print(f"Repository {repo_name} created successfully.")
        return response.json()
    else:
        raise Exception(f"Failed to create repository {repo_name}. Response: {response.json()}")
    
    

def enable_github_pages(repo_name: str):
    # Placeholder function to enable GitHub Pages
    headers = {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github.v3+json"
    }

    payload = {
        "build_type": "legacy",
        "source": {
            "branch": "main",
            "path": "/"
        }
    }

    response = requests.post(
        f"https://api.github.com/repos/23f2001952/{repo_name}/pages",
        headers=headers,
        json=payload
    )
    if response.status_code == 201:
        print(f"GitHub Pages enabled for repository {repo_name}.")
        return response.json()
    else:
        raise Exception(f"Failed to enable GitHub Pages for repository {repo_name}. Response: {response.json()}")

def get_latest_commit_sha(repo_name: str, branch: str = "main"):
    headers = {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github.v3+json"
    }
    response = requests.get(
        f"https://api.github.com/repos/23f2001952/{repo_name}/commits/{branch}",
        headers=headers
    )
    if response.status_code == 200:
        commit_data = response.json()
        return commit_data['sha']
    else:
        raise Exception(f"Failed to get latest commit SHA for repository {repo_name}. Response: {response.json()}")

def send_evaluation_response(evaluation_url: str, email: str, task: str, round_num: int, nonce: str, repo_name: str, commit_sha: str, github_username: str = "23f2001952"):
    """
    Send the evaluation response back to the evaluation endpoint
    """
    repo_url = f"https://github.com/{github_username}/{repo_name}"
    pages_url = f"https://{github_username}.github.io/{repo_name}/"
    
    response_payload = {
        "email": email,
        "task": task,
        "round": round_num,
        "nonce": nonce,
        "repo_url": repo_url,
        "commit_sha": commit_sha,
        "pages_url": pages_url
    }
    
    try:
        response = requests.post(
            evaluation_url,
            json=response_payload,
            headers={"Content-Type": "application/json"}
        )
        
        if response.status_code in [200, 201, 204]:
            print(f"Evaluation response sent successfully to {evaluation_url}")
            return True
        else:
            print(f"Failed to send evaluation response. Status: {response.status_code}, Response: {response.text}")
            return False
    except Exception as e:
        print(f"Error sending evaluation response: {str(e)}")
        return False

def push_files_to_repo(repo_name: str, files: list[dict], round: int = 1):
    """
    Push files to repository in a SINGLE ATOMIC COMMIT using Git Tree API
    This ensures all files are committed together in the correct order
    Skips only LICENSE files (README.md should be uploaded)
    """
    print(f"\n📦 Pushing {len(files)} files to repo: {repo_name} in a single atomic commit")
    
    # Files that are auto-created by GitHub and should NOT be overwritten
    protected_files = ['LICENSE']
    
    headers = {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github.v3+json"
    }
    
    # Step 1: Filter and validate files
    valid_files = []
    skipped_files = []
    
    for file in files:
        file_name = file.get('name')
        file_content = file.get('content')
        
        if not file_name or not file_content:
            print(f"⚠️  Skipping file with missing name or content")
            continue
        
        # Skip only LICENSE files that were auto-created by GitHub
        if file_name in protected_files:
            existing_sha = get_file_sha(repo_name, file_name)
            if existing_sha:
                print(f"⏭️  Skipping {file_name} (auto-created by GitHub)")
                skipped_files.append(file_name)
                continue
        
        # Validate base64 content
        try:
            base64.b64decode(file_content)
            valid_files.append(file)
            print(f"✓ Validated {file_name}")
        except Exception as e:
            print(f"❌ ERROR: File {file_name} has invalid base64 content")
            print(f"   Content type: {type(file_content)}")
            print(f"   Content preview: {str(file_content)[:100]}...")
            raise Exception(f"File {file_name} content is not valid Base64: {str(e)}")
    
    if not valid_files:
        print("⚠️  No valid files to push!")
        return None
    
    # Step 2: Sort files for proper commit order
    # Priority: index.html first, README.md second, data files last
    def file_priority(file):
        name = file.get('name', '').lower()
        if name == 'index.html':
            return 0
        elif name == 'readme.md':
            return 1
        elif any(name.endswith(ext) for ext in ['.csv', '.json', '.txt', '.xml', '.dat']):
            return 99  # Data files last (loaded by index.html)
        else:
            return 50  # CSS, JS, images in the middle
    
    sorted_files = sorted(valid_files, key=file_priority)
    print(f"\n📋 File commit order: {' → '.join([f['name'] for f in sorted_files])}")
    
    # Step 3: Get current commit SHA
    print(f"\n📍 Getting current commit SHA...")
    ref_response = requests.get(
        f"https://api.github.com/repos/23f2001952/{repo_name}/git/ref/heads/main",
        headers=headers
    )
    
    if ref_response.status_code != 200:
        raise Exception(f"Failed to get current commit: {ref_response.json()}")
    
    current_commit_sha = ref_response.json()['object']['sha']
    print(f"   Current HEAD: {current_commit_sha[:7]}")
    
    # Step 4: Get base tree SHA
    commit_response = requests.get(
        f"https://api.github.com/repos/23f2001952/{repo_name}/git/commits/{current_commit_sha}",
        headers=headers
    )
    
    if commit_response.status_code != 200:
        raise Exception(f"Failed to get commit details: {commit_response.json()}")
    
    base_tree_sha = commit_response.json()['tree']['sha']
    print(f"   Base tree: {base_tree_sha[:7]}")
    
    # Step 5: Create blobs and tree items for all files
    print(f"\n🌳 Creating Git objects for {len(sorted_files)} files...")
    tree_items = []
    
    for file in sorted_files:
        file_name = file.get('name')
        file_content = file.get('content')
        
        # Create blob
        blob_response = requests.post(
            f"https://api.github.com/repos/23f2001952/{repo_name}/git/blobs",
            headers=headers,
            json={
                "content": file_content,
                "encoding": "base64"
            }
        )
        
        if blob_response.status_code != 201:
            raise Exception(f"Failed to create blob for {file_name}: {blob_response.json()}")
        
        blob_sha = blob_response.json()['sha']
        print(f"   ✓ Blob for {file_name}: {blob_sha[:7]}")
        
        tree_items.append({
            "path": file_name,
            "mode": "100644",  # Regular file
            "type": "blob",
            "sha": blob_sha
        })
    
    # Step 6: Create tree
    tree_response = requests.post(
        f"https://api.github.com/repos/23f2001952/{repo_name}/git/trees",
        headers=headers,
        json={
            "base_tree": base_tree_sha,
            "tree": tree_items
        }
    )
    
    if tree_response.status_code != 201:
        raise Exception(f"Failed to create tree: {tree_response.json()}")
    
    new_tree_sha = tree_response.json()['sha']
    print(f"   ✓ Created tree: {new_tree_sha[:7]}")
    
    # Step 7: Create single commit with all files
    print(f"\n💾 Creating atomic commit...")
    file_list = ", ".join([f['name'] for f in sorted_files])
    commit_message = f"Add {len(sorted_files)} files: {file_list}"
    
    commit_create_response = requests.post(
        f"https://api.github.com/repos/23f2001952/{repo_name}/git/commits",
        headers=headers,
        json={
            "message": commit_message,
            "tree": new_tree_sha,
            "parents": [current_commit_sha]
        }
    )
    
    if commit_create_response.status_code != 201:
        raise Exception(f"Failed to create commit: {commit_create_response.json()}")
    
    new_commit_sha = commit_create_response.json()['sha']
    print(f"   ✓ Commit: {new_commit_sha[:7]}")
    print(f"   Message: {commit_message}")
    
    # Step 8: Update main branch reference
    print(f"\n🔄 Updating main branch...")
    ref_update_response = requests.patch(
        f"https://api.github.com/repos/23f2001952/{repo_name}/git/refs/heads/main",
        headers=headers,
        json={
            "sha": new_commit_sha,
            "force": False
        }
    )
    
    if ref_update_response.status_code != 200:
        raise Exception(f"Failed to update reference: {ref_update_response.json()}")
    
    print(f"   ✓ Updated to {new_commit_sha[:7]}")
    
    if skipped_files:
        print(f"\n📝 Skipped {len(skipped_files)} protected file(s): {', '.join(skipped_files)}")
    
    print(f"\n✅ All {len(sorted_files)} files committed atomically!")
    print(f"   Single commit SHA: {new_commit_sha}")
    print(f"   Files in proper order: index.html loads before data files\n")
    
    return new_commit_sha
        
def generate_code_with_aipipe(brief, checks, attachments, round_num=1):
    """
    Call AIPipe API to generate code files based on brief and attachments
    """
    # Construct the prompt based on round
    if round_num == 1:
        readme_instruction = """
- README.md (REQUIRED - Professional documentation with:
  * Project title and description
  * Features list
  * How to use/access the GitHub Pages site
  * Brief technical overview
  * Any special notes or requirements)
"""
    else:  # Round 2
        readme_instruction = """
- README.md (REQUIRED - Updated professional documentation with:
  * Updated project description reflecting new changes
  * Updated features list
  * How to use the updated version
  * Changelog or what's new in this version
  * Technical overview of changes)
"""
    
    prompt = f"""
You are a code generator. Generate complete code files for the following task:

Brief: {brief}

Requirements (must pass these checks):
{chr(10).join(f"- {check}" for check in checks)}

Attachments provided:
{chr(10).join(f"- {att['name']}" for att in attachments)}

This is Round {round_num} of development.

IMPORTANT REQUIREMENTS:
1. You MUST generate an index.html file as the main entry point for GitHub Pages
2. You MUST generate a professional README.md file
3. DO NOT generate LICENSE files (GitHub auto-creates LICENSE)
4. Generate all necessary application files (HTML, CSS, JS, etc.)

Generate the following files as a JSON array:
- index.html (REQUIRED - main HTML file for GitHub Pages)
{readme_instruction}- Any additional files needed (CSS, JS, images, etc.)

Return ONLY a valid JSON array in this format:
[
  {{"name": "index.html", "content": "<!DOCTYPE html>..."}},
  {{"name": "README.md", "content": "# Project Title\\n\\n## Description..."}},
  {{"name": "style.css", "content": "body {{ margin: 0; }}"}}
]

Return the actual file content, NOT base64 encoded. Just plain text content.
Make sure:
- index.html is a complete, functional HTML file that can be deployed to GitHub Pages
- README.md is professional and well-formatted in Markdown
- All files work together as a cohesive project
"""

    headers = {
        "Authorization": f"Bearer {AIPIPE_API_KEY}",
        "Content-Type": "application/json"
    }

    round_context = "initial project setup" if round_num == 1 else "project update with improvements"
    
    payload = {
        "model": "gpt-4",
        "messages": [
            {"role": "system", "content": f"You are a helpful coding assistant that generates complete, production-ready code. Always include an index.html and README.md file for web projects. This is Round {round_num} - {round_context}. Do not generate LICENSE files."},
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.7
    }

    response = requests.post(
        f"{AIPIPE_BASE_URL}/chat/completions",
        headers=headers,
        json=payload
    )

    if response.status_code == 200:
        result = response.json()
        # Extract the generated content
        generated_content = result['choices'][0]['message']['content']
        
        # Clean up the response if it contains markdown code blocks
        if "```json" in generated_content:
            generated_content = generated_content.split("```json")[1].split("```")[0].strip()
        elif "```" in generated_content:
            generated_content = generated_content.split("```")[1].split("```")[0].strip()
        
        # Parse JSON response
        import json
        files = json.loads(generated_content)
        
        # Validate that required files are present
        has_index = any(file.get('name', '').lower() == 'index.html' for file in files)
        has_readme = any(file.get('name', '').lower() == 'readme.md' for file in files)
        
        if not has_index:
            raise Exception("Generated files must include index.html for GitHub Pages")
        if not has_readme:
            raise Exception("Generated files must include README.md for documentation")
        
        # Encode the content to base64
        encoded_files = []
        for file in files:
            name = file['name']
            content = file['content']
            
            try:
                # Ensure content is a string
                if not isinstance(content, str):
                    content = str(content)
                
                # Encode content to base64 (UTF-8)
                encoded_content = base64.b64encode(content.encode('utf-8')).decode('utf-8')
                
                # Validate the base64 encoding
                # Try to decode it back to ensure it's valid
                base64.b64decode(encoded_content)
                
                encoded_files.append({
                    "name": name,
                    "content": encoded_content
                })
                
            except Exception as e:
                print(f"⚠️  Error encoding file {name}: {str(e)}")
                print(f"Content type: {type(content)}, Length: {len(str(content))}")
                raise Exception(f"Failed to encode file {name} to base64: {str(e)}")
        
        return encoded_files
    else:
        raise Exception(f"AIPipe API call failed: {response.status_code} - {response.text}")


def write_code_with_llm(data, round_num=1):
    # Use the brief, checks and attachments to generate code files
    brief = data.brief
    checks = data.checks
    attachments = data.attachments
    
    # Call AIPipe to generate code (pass round number)
    files = generate_code_with_aipipe(brief, checks, attachments, round_num)
    
    # Filter out LICENSE files only (README.md should be kept!)
    protected_files = ['LICENSE', 'LICENSE.md', 'LICENSE.txt']
    filtered_files = []
    
    for file in files:
        if file.get('name') in protected_files:
            print(f"🚫 Filtering out {file.get('name')} from AI-generated files (GitHub auto-creates this)")
        else:
            filtered_files.append(file)
    
    # Add original attachments (already base64 encoded from data URI)
    for attachment in attachments:
        name = attachment.get('name')
        url = attachment.get('url', '')
        
        if not name or not url:
            print(f"⚠️  Skipping attachment with missing name or URL")
            continue
        
        try:
            # Extract base64 content from data URI
            if ',' in url:
                header, encoded = url.split(",", 1)
                
                # Validate it's actually base64
                # Try to decode to ensure it's valid
                base64.b64decode(encoded)
                
                filtered_files.append({
                    "name": name,
                    "content": encoded  # Already base64 encoded
                })
                print(f"✓ Added attachment: {name}")
            else:
                print(f"⚠️  Skipping attachment {name}: Invalid data URI format")
                
        except Exception as e:
            print(f"⚠️  Error processing attachment {name}: {str(e)}")
            continue

    return filtered_files

def get_all_repo_files(repo_name: str, path: str = "", branch: str = "main"):
    """
    Get all files in the repository recursively
    Returns a list of file paths
    """
    headers = {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github.v3+json"
    }
    
    all_files = []
    
    try:
        response = requests.get(
            f"https://api.github.com/repos/23f2001952/{repo_name}/contents/{path}?ref={branch}",
            headers=headers
        )
        
        if response.status_code == 200:
            contents = response.json()
            for item in contents:
                if item['type'] == 'file':
                    all_files.append({
                        'path': item['path'],
                        'sha': item['sha'],
                        'name': item['name']
                    })
                elif item['type'] == 'dir':
                    # Recursively get files from subdirectories
                    all_files.extend(get_all_repo_files(repo_name, item['path'], branch))
        
        return all_files
    except Exception as e:
        print(f"Error getting repo files: {str(e)}")
        return []

def delete_file_from_repo(repo_name: str, file_path: str, file_sha: str, branch: str = "main"):
    """
    Delete a file from the repository
    """
    headers = {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github.v3+json"
    }
    
    payload = {
        "message": f"Delete {file_path}",
        "sha": file_sha,
        "branch": branch
    }
    
    try:
        response = requests.delete(
            f"https://api.github.com/repos/23f2001952/{repo_name}/contents/{file_path}",
            headers=headers,
            json=payload
        )
        
        if response.status_code in [200, 204]:
            print(f"✓ Deleted file: {file_path}")
            return True
        else:
            print(f"✗ Failed to delete {file_path}: {response.status_code}")
            return False
    except Exception as e:
        print(f"Error deleting file {file_path}: {str(e)}")
        return False

def get_file_sha(repo_name: str, file_path: str, branch: str = "main"):
    """
    Get the SHA of an existing file in the repository (needed for updates)
    """
    headers = {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github.v3+json"
    }
    response = requests.get(
        f"https://api.github.com/repos/23f2001952/{repo_name}/contents/{file_path}?ref={branch}",
        headers=headers
    )
    if response.status_code == 200:
        return response.json()['sha']
    else:
        # File doesn't exist, return None (will be created)
        return None

def update_files_in_repo(repo_name: str, files: list[dict]):
    """
    Update existing files in the repository (for round 2) using ATOMIC COMMIT
    Strategy: Create a single commit that removes old files and adds new ones
    This ensures all files are updated together in proper order
    README.md will be updated with new content, LICENSE is preserved
    """
    print(f"\n📦 Starting Round 2 file update for repo: {repo_name}")
    
    headers = {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github.v3+json"
    }
    
    # Step 1: Get all existing files in the repo
    print("📋 Step 1: Getting existing files...")
    existing_files = get_all_repo_files(repo_name)
    print(f"   Found {len(existing_files)} existing files")
    
    # Step 2: Filter and validate new files
    print(f"\n📋 Step 2: Validating {len(files)} new files...")
    valid_files = []
    
    for file in files:
        file_name = file.get('name')
        file_content = file.get('content')
        
        if not file_name or not file_content:
            continue
        
        # Validate base64 content
        try:
            base64.b64decode(file_content)
            valid_files.append(file)
            print(f"   ✓ Validated {file_name}")
        except Exception as e:
            print(f"❌ ERROR: File {file_name} has invalid base64 content")
            raise Exception(f"File {file_name} content is not valid Base64: {str(e)}")
    
    # Step 3: Sort files for proper commit order
    def file_priority(file):
        name = file.get('name', '').lower()
        if name == 'index.html':
            return 0
        elif name == 'readme.md':
            return 1
        elif any(name.endswith(ext) for ext in ['.csv', '.json', '.txt', '.xml', '.dat']):
            return 99
        else:
            return 50
    
    sorted_files = sorted(valid_files, key=file_priority)
    print(f"\n📋 File order: {' → '.join([f['name'] for f in sorted_files])}")
    
    # Step 4: Get current commit SHA
    print(f"\n� Step 3: Getting current commit...")
    ref_response = requests.get(
        f"https://api.github.com/repos/23f2001952/{repo_name}/git/ref/heads/main",
        headers=headers
    )
    
    if ref_response.status_code != 200:
        raise Exception(f"Failed to get current commit: {ref_response.json()}")
    
    current_commit_sha = ref_response.json()['object']['sha']
    print(f"   Current HEAD: {current_commit_sha[:7]}")
    
    # Step 5: Get current commit to find its tree
    commit_response = requests.get(
        f"https://api.github.com/repos/23f2001952/{repo_name}/git/commits/{current_commit_sha}",
        headers=headers
    )
    
    if commit_response.status_code != 200:
        raise Exception(f"Failed to get commit details: {commit_response.json()}")
    
    base_tree_sha = commit_response.json()['tree']['sha']
    
    # Step 6: Create new tree with only LICENSE + new files
    print(f"\n🌳 Step 4: Creating new tree (removing old files, adding new ones)...")
    tree_items = []
    
    # First, preserve LICENSE file
    license_file = next((f for f in existing_files if f['name'] == 'LICENSE'), None)
    if license_file:
        tree_items.append({
            "path": "LICENSE",
            "mode": "100644",
            "type": "blob",
            "sha": license_file['sha']
        })
        print(f"   ✓ Preserving LICENSE: {license_file['sha'][:7]}")
    
    # Then, create blobs for all new files
    for file in sorted_files:
        file_name = file.get('name')
        file_content = file.get('content')
        
        # Create blob
        blob_response = requests.post(
            f"https://api.github.com/repos/23f2001952/{repo_name}/git/blobs",
            headers=headers,
            json={
                "content": file_content,
                "encoding": "base64"
            }
        )
        
        if blob_response.status_code != 201:
            raise Exception(f"Failed to create blob for {file_name}: {blob_response.json()}")
        
        blob_sha = blob_response.json()['sha']
        print(f"   ✓ Blob for {file_name}: {blob_sha[:7]}")
        
        tree_items.append({
            "path": file_name,
            "mode": "100644",
            "type": "blob",
            "sha": blob_sha
        })
    
    # Create tree (WITHOUT base_tree to start fresh, only our tree_items)
    tree_response = requests.post(
        f"https://api.github.com/repos/23f2001952/{repo_name}/git/trees",
        headers=headers,
        json={
            "tree": tree_items  # No base_tree = fresh tree with only what we specify
        }
    )
    
    if tree_response.status_code != 201:
        raise Exception(f"Failed to create tree: {tree_response.json()}")
    
    new_tree_sha = tree_response.json()['sha']
    print(f"   ✓ Created tree: {new_tree_sha[:7]}")
    
    # Step 7: Create single atomic commit
    print(f"\n💾 Step 5: Creating atomic commit for Round 2 update...")
    file_list = ", ".join([f['name'] for f in sorted_files])
    commit_message = f"Round 2 update: Replace all files with {len(sorted_files)} new files ({file_list})"
    
    commit_create_response = requests.post(
        f"https://api.github.com/repos/23f2001952/{repo_name}/git/commits",
        headers=headers,
        json={
            "message": commit_message,
            "tree": new_tree_sha,
            "parents": [current_commit_sha]
        }
    )
    
    if commit_create_response.status_code != 201:
        raise Exception(f"Failed to create commit: {commit_create_response.json()}")
    
    new_commit_sha = commit_create_response.json()['sha']
    print(f"   ✓ Commit: {new_commit_sha[:7]}")
    
    # Step 8: Update main branch reference
    print(f"\n🔄 Step 6: Updating main branch...")
    ref_update_response = requests.patch(
        f"https://api.github.com/repos/23f2001952/{repo_name}/git/refs/heads/main",
        headers=headers,
        json={
            "sha": new_commit_sha,
            "force": False
        }
    )
    
    if ref_update_response.status_code != 200:
        raise Exception(f"Failed to update reference: {ref_update_response.json()}")
    
    print(f"   ✓ Updated to {new_commit_sha[:7]}")
    
    # Calculate what was removed
    old_file_names = {f['name'] for f in existing_files}
    new_file_names = {f['name'] for f in sorted_files}
    new_file_names.add('LICENSE')  # We kept this
    removed_files = old_file_names - new_file_names
    
    print(f"\n✅ Round 2 atomic update complete!")
    print(f"   Single commit SHA: {new_commit_sha}")
    print(f"   Removed {len(removed_files)} old files: {', '.join(removed_files) if removed_files else 'none'}")
    print(f"   Added {len(sorted_files)} new files in proper order")
    print(f"   Preserved: LICENSE\n")
    
    return new_commit_sha

def execute_round1_logic(data):
    # Round 1: Create new repository and deploy
    repo_name = f'{data.task}-{data.nonce}'
    
    # Generate code with Round 1 context
    files = write_code_with_llm(data, round_num=1)
    
    create_github_repo(repo_name)
    enable_github_pages(repo_name)
    commit_sha = push_files_to_repo(repo_name, files, data.round)
    
    # Send evaluation response
    send_evaluation_response(
        evaluation_url=data.evaluation_url,
        email=data.email,
        task=data.task,
        round_num=data.round,
        nonce=data.nonce,
        repo_name=repo_name,
        commit_sha=commit_sha
    )
    
    return {
        "repo_name": repo_name,
        "commit_sha": commit_sha,
        "pages_url": f"https://23f2001952.github.io/{repo_name}/"
    }

def execute_round2_logic(data):
    """
    Round 2: Update existing repository with new/updated files
    The repo was created in round 1, now we update it
    """
    # The repo name should be the same as round 1 (based on task, not nonce)
    # Extract task name without the nonce from round 1
    repo_name = f'{data.task}-{data.nonce}'
    
    # Generate updated code with Round 2 context (includes updated README)
    files = write_code_with_llm(data, round_num=2)
    
    # Update files in existing repository
    commit_sha = update_files_in_repo(repo_name, files)
    
    # Send evaluation response
    send_evaluation_response(
        evaluation_url=data.evaluation_url,
        email=data.email,
        task=data.task,
        round_num=data.round,
        nonce=data.nonce,
        repo_name=repo_name,
        commit_sha=commit_sha
    )
    
    return {
        "repo_name": repo_name,
        "commit_sha": commit_sha,
        "pages_url": f"https://23f2001952.github.io/{repo_name}/"
    }

@app.get("/")
async def root():
    return {"message": "Welcome to the FastAPI server"}

@app.post("/api/task1")
async def receive_data(request_data: RequestData):
    """
    POST endpoint that accepts JSON with a secret field
    and validates it before processing
    """
    # Validate the secret
    if request_data.secret != SECRET_KEY:
        raise HTTPException(status_code=401, detail="Invalid secret key")
    
    print(f"Processing round {request_data.round}")
    
    if request_data.round == 1:
        # Special processing for round 1
        result = execute_round1_logic(request_data)
        return {
            "status": "success",
            "message": f"Round {request_data.round} processed successfully",
            "email": request_data.email,
            "task": request_data.task,
            "nonce": request_data.nonce,
            "repo_url": f"https://github.com/23f2001952/{result['repo_name']}",
            "commit_sha": result['commit_sha'],
            "pages_url": result['pages_url']
        }
    elif request_data.round == 2:
        # Special processing for round 2
        result = execute_round2_logic(request_data)
        return {
            "status": "success",
            "message": f"Round {request_data.round} processed successfully",
            "email": request_data.email,
            "task": request_data.task,
            "nonce": request_data.nonce,
            "repo_url": f"https://github.com/23f2001952/{result['repo_name']}",
            "commit_sha": result['commit_sha'],
            "pages_url": result['pages_url']
        }
    else:
        raise HTTPException(status_code=400, detail="Invalid round number")
    
    # Process the data if secret is valid
    return {
        "status": "success",
        "message": f"Round {request_data.round} processed successfully",
        "email": request_data.email,
        "task": request_data.task,
        "nonce": request_data.nonce
    }

if __name__ == "__main__":
    import uvicorn  
    uvicorn.run(app, host="0.0.0.0", port=8000)
