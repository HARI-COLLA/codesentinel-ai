#!/usr/bin/env python3
"""
Script to install and configure static analyzers for CodeSentinel AI.
"""

import subprocess
import sys
import os
from pathlib import Path


def print_header(text: str) -> None:
    """Print a formatted header."""
    print("\n" + "=" * 60)
    print(f" {text}")
    print("=" * 60)


def run_command(cmd: list, description: str) -> bool:
    """Run a shell command and print status."""
    print(f"🔧 {description}...", end=" ", flush=True)
    
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=True,
        )
        print("✅")
        if result.stdout.strip():
            print(f"   Output: {result.stdout.strip()}")
        return True
    except subprocess.CalledProcessError as e:
        print("❌")
        print(f"   Error: {e.stderr.strip()}")
        return False
    except FileNotFoundError:
        print("❌")
        print(f"   Command not found: {cmd[0]}")
        return False


def check_python_version() -> bool:
    """Check Python version compatibility."""
    print("🐍 Checking Python version...", end=" ", flush=True)
    
    if sys.version_info < (3, 8):
        print("❌")
        print(f"   Python 3.8+ required, found {sys.version}")
        return False
    
    print(f"✅ {sys.version}")
    return True


def check_pip() -> bool:
    """Check if pip is available."""
    print("📦 Checking pip...", end=" ", flush=True)
    
    try:
        subprocess.run(
            [sys.executable, "-m", "pip", "--version"],
            capture_output=True,
            check=True,
        )
        print("✅")
        return True
    except subprocess.CalledProcessError:
        print("❌")
        print("   pip not found. Please install pip.")
        return False


def install_semgrep() -> bool:
    """Install Semgrep."""
    print_header("Installing Semgrep")
    
    # Check if semgrep is already installed
    try:
        subprocess.run(["semgrep", "--version"], capture_output=True, check=True)
        print("✅ Semgrep already installed")
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        pass
    
    # Try different installation methods
    methods = [
        # Method 1: pip install
        ([sys.executable, "-m", "pip", "install", "semgrep"], "pip install"),
        
        # Method 2: pipx (recommended)
        (["pipx", "install", "semgrep"], "pipx install"),
        
        # Method 3: Homebrew (macOS)
        (["brew", "install", "semgrep"], "Homebrew"),
        
        # Method 4: Direct download
        (["curl", "-L", "https://github.com/returntocorp/semgrep/releases/latest/download/semgrep-core.exe", "-o", "/usr/local/bin/semgrep-core"], "direct download"),
    ]
    
    for cmd, method_name in methods:
        if run_command(cmd, f"Trying {method_name}"):
            # Verify installation
            try:
                subprocess.run(["semgrep", "--version"], capture_output=True, check=True)
                print("✅ Semgrep installed successfully")
                return True
            except:
                continue
    
    print("❌ Failed to install Semgrep")
    print("\nManual installation options:")
    print("1. pip install semgrep")
    print("2. brew install semgrep (macOS)")
    print("3. Download from: https://github.com/returntocorp/semgrep")
    return False


def install_bandit() -> bool:
    """Install Bandit."""
    print_header("Installing Bandit")
    
    # Try pip install
    if run_command([sys.executable, "-m", "pip", "install", "bandit"], "pip install"):
        # Verify installation
        try:
            subprocess.run(["bandit", "--version"], capture_output=True, check=True)
            print("✅ Bandit installed successfully")
            return True
        except:
            pass
    
    print("❌ Failed to install Bandit")
    return False


def install_ruff() -> bool:
    """Install Ruff."""
    print_header("Installing Ruff")
    
    # Try different installation methods
    methods = [
        # Method 1: pip install
        ([sys.executable, "-m", "pip", "install", "ruff"], "pip install"),
        
        # Method 2: pipx
        (["pipx", "install", "ruff"], "pipx install"),
        
        # Method 3: Homebrew (macOS)
        (["brew", "install", "ruff"], "Homebrew"),
        
        # Method 4: Cargo (Rust)
        (["cargo", "install", "ruff"], "Cargo"),
    ]
    
    for cmd, method_name in methods:
        if run_command(cmd, f"Trying {method_name}"):
            # Verify installation
            try:
                subprocess.run(["ruff", "--version"], capture_output=True, check=True)
                print("✅ Ruff installed successfully")
                return True
            except:
                continue
    
    print("❌ Failed to install Ruff")
    return False


def create_test_files() -> bool:
    """Create test files to verify analyzer functionality."""
    print_header("Creating Test Files")
    
    test_dir = Path("test_analysis")
    test_dir.mkdir(exist_ok=True)
    
    # Create a safe Python file
    safe_py = test_dir / "safe.py"
    safe_py.write_text("""
def hello():
    print("Hello, World!")
    return True

def calculate(x, y):
    return x + y
""")
    print(f"✅ Created {safe_py}")
    
    # Create a file with potential issues
    insecure_py = test_dir / "insecure.py"
    insecure_py.write_text("""
import subprocess
import pickle

# Potential security issues
password = "secret123"  # Hardcoded password
subprocess.run("ls -la", shell=True)  # Shell injection risk

# Pickle with untrusted data (simulated)
data = pickle.dumps({"test": "data"})

# Long line that violates PEP 8
print("This is a very long line that definitely exceeds the typical 88 character limit and should trigger style violations in most linters including Ruff")
""")
    print(f"✅ Created {insecure_py}")
    
    return True


def test_analyzers() -> bool:
    """Test that all analyzers work correctly."""
    print_header("Testing Analyzers")
    
    test_file = "test_analysis/insecure.py"
    
    tests = [
        ("Semgrep", ["semgrep", "--config", "p/python", "--json", test_file]),
        ("Bandit", ["bandit", "-f", "json", "-r", test_file]),
        ("Ruff", ["ruff", "check", "--output-format", "json", test_file]),
    ]
    
    all_passed = True
    
    for name, cmd in tests:
        print(f"🔍 Testing {name}...", end=" ", flush=True)
        
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30,
            )
            
            if result.returncode in [0, 1]:  # 0 = no issues, 1 = issues found
                print("✅")
                
                # Try to parse JSON output
                try:
                    import json
                    data = json.loads(result.stdout)
                    
                    if name == "Semgrep":
                        issues = len(data.get("results", []))
                    elif name == "Bandit":
                        issues = len(data.get("results", []))
                    elif name == "Ruff":
                        issues = len(data)
                    
                    print(f"   Found {issues} issues")
                    
                except json.JSONDecodeError:
                    print(f"   Could not parse JSON output")
                    
            else:
                print("❌")
                print(f"   Exit code: {result.returncode}")
                print(f"   Error: {result.stderr[:200]}")
                all_passed = False
                
        except subprocess.TimeoutError:
            print("⏱️")
            print("   Timeout")
            all_passed = False
        except FileNotFoundError:
            print("❌")
            print(f"   {name} not found")
            all_passed = False
    
    return all_passed


def create_dockerfile_additions() -> None:
    """Create Dockerfile additions for analyzers."""
    print_header("Creating Dockerfile Additions")
    
    docker_content = """
# Static Analyzers Installation
RUN apt-get update && apt-get install -y \\
    curl \\
    && rm -rf /var/lib/apt/lists/*

# Install Semgrep
RUN pip install semgrep

# Install Bandit
RUN pip install bandit

# Install Ruff
RUN pip install ruff

# Verify installations
RUN semgrep --version && \\
    bandit --version && \\
    ruff --version
"""
    
    dockerfile_path = Path("Dockerfile.analyzers")
    dockerfile_path.write_text(docker_content)
    
    print(f"✅ Created {dockerfile_path}")
    print("\nAdd the following to your Dockerfile:")
    print(docker_content)


def main() -> None:
    """Main installation script."""
    print_header("CodeSentinel AI - Static Analyzers Setup")
    print("This script will install and configure static analyzers.")
    print("Required: Semgrep, Bandit, Ruff")
    
    # Check prerequisites
    if not check_python_version():
        sys.exit(1)
    
    if not check_pip():
        sys.exit(1)
    
    # Install analyzers
    install_semgrep()
    install_bandit()
    install_ruff()
    
    # Create test files
    create_test_files()
    
    # Test analyzers
    if test_analyzers():
        print("\n🎉 All analyzers installed and working!")
    else:
        print("\n⚠️ Some analyzers may not be working correctly.")
        print("   Check the output above for errors.")
    
    # Create Dockerfile additions
    create_dockerfile_additions()
    
    print_header("Next Steps")
    print("1. Add the Dockerfile additions to your backend Dockerfile")
    print("2. Update requirements.txt with analyzer packages")
    print("3. Run the analyzers in your development environment")
    print("4. Test with: python -m pytest tests/test_static_analyzers.py")
    
    print("\n📋 Required packages for requirements.txt:")
    print("semgrep>=1.48.0")
    print("bandit>=1.7.5")
    print("ruff>=0.1.6")


if __name__ == "__main__":
    main()