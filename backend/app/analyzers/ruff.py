import asyncio
import json
import tempfile
from pathlib import Path
from typing import Dict, List, Optional
import subprocess

from app.config import settings
from app.core.exceptions import StaticAnalysisError


class RuffAnalyzer:
    """Ruff analyzer for Python code quality and linting."""
    
    def __init__(self):
        self.timeout = settings.RUFF_TIMEOUT
        self.rule_categories = {
            "all": ["--select", "ALL"],  # All rules
            "security": ["--select", "S"],  # Security rules
            "bug": ["--select", "B"],  # Bug detection
            "complexity": ["--select", "C"],  # Complexity
            "performance": ["--select", "PERF"],  # Performance
            "style": ["--select", "A", "ANN", "ARG", "ASYNC", "B", "BLE", "C", "COM", "DTZ", "EM", "ERA", "EXE", "F", "FBT", "ICN", "INP", "ISC", "LOG", "N", "PD", "PGH", "PIE", "PL", "PT", "PYI", "Q", "RET", "RSE", "RUF", "S", "SIM", "SLF", "T", "TID", "TRY", "UP", "W", "YTT"],  # All style rules
            "maintainability": ["--select", "C", "RUF"],  # Complexity and Ruff-specific
        }
    
    async def analyze(
        self,
        code_content: str,
        file_path: str,
        category: str = "style",
    ) -> List[Dict]:
        """
        Analyze Python code using Ruff.
        
        Args:
            code_content: The Python code content to analyze
            file_path: The file path (for context)
            category: Which category to analyze (all, security, bug, complexity, performance, style, maintainability)
            
        Returns:
            List of findings from Ruff
        """
        if category not in self.rule_categories:
            raise StaticAnalysisError(f"Unknown category: {category}")
        
        # Create temporary file with code content
        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".py",
            delete=False,
            encoding="utf-8",
        ) as temp_file:
            temp_file.write(code_content)
            temp_file_path = temp_file.name
        
        try:
            # Run Ruff
            findings = await self._run_ruff(
                temp_file_path,
                file_path,
                category,
            )
            
            return findings
            
        except Exception as e:
            raise StaticAnalysisError(f"Ruff analysis failed: {e}")
        
        finally:
            # Clean up temporary file
            Path(temp_file_path).unlink(missing_ok=True)
    
    async def _run_ruff(
        self,
        file_path: str,
        original_path: str,
        category: str,
    ) -> List[Dict]:
        """Run Ruff analysis."""
        try:
            # Build command
            cmd = [
                "ruff",
                "check",
                "--output-format", "json",  # JSON output format
                file_path,
            ]
            
            # Add category selection
            cmd.extend(self.rule_categories[category])
            
            # Run command with timeout
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            
            try:
                stdout, stderr = await asyncio.wait_for(
                    process.communicate(),
                    timeout=self.timeout,
                )
            except asyncio.TimeoutError:
                process.kill()
                await process.wait()
                raise StaticAnalysisError("Ruff timeout")
            
            # Ruff returns 0 for no issues, 1 for issues found, 2 for error
            if process.returncode == 2:
                stderr_text = stderr.decode("utf-8", errors="ignore")
                raise StaticAnalysisError(f"Ruff error: {stderr_text}")
            
            # Parse results
            output = stdout.decode("utf-8", errors="ignore")
            if not output:
                return []
            
            results = json.loads(output)
            
            # Convert Ruff results to our format
            findings = []
            for result in results:
                finding = self._parse_ruff_result(result, original_path, category)
                if finding:
                    findings.append(finding)
            
            return findings
            
        except json.JSONDecodeError as e:
            raise StaticAnalysisError(f"Failed to parse Ruff JSON output: {e}")
        except Exception as e:
            raise StaticAnalysisError(f"Ruff execution failed: {e}")
    
    def _parse_ruff_result(
        self,
        result: Dict,
        file_path: str,
        category: str,
    ) -> Optional[Dict]:
        """Parse Ruff result into our finding format."""
        try:
            # Extract relevant information
            code = result.get("code", "")
            message = result.get("message", "")
            location = result.get("location", {})
            end_location = result.get("end_location", {})
            
            # Get line numbers
            line_number = location.get("row", 1)
            end_line = end_location.get("row", line_number)
            
            # Get column numbers for context
            column = location.get("column", 1)
            end_column = end_location.get("column", column)
            
            # Map Ruff codes to severity and category
            severity, our_category = self._map_ruff_code(code, category)
            
            # Generate title
            title = self._generate_title(code, message)
            
            # Generate fingerprint for deduplication
            fingerprint = f"ruff:{code}:{file_path}:{line_number}:{column}"
            
            return {
                "file_path": file_path,
                "line_number": line_number,
                "end_line": end_line,
                "column": column,
                "end_column": end_column,
                "severity": severity,
                "category": our_category,
                "title": title,
                "description": message,
                "suggested_fix": self._generate_suggested_fix(code, message),
                "source": "static_analysis",
                "confidence": 0.8,  # Ruff findings are usually reliable
                "fingerprint": fingerprint,
                "metadata": {
                    "code": code,
                    "url": f"https://docs.astral.sh/ruff/rules/{code.lower()}",
                    "fixable": (result.get("fix") or {}).get("applicability") == "Safe",
                },
            }
            
        except Exception as e:
            print(f"Warning: Failed to parse Ruff result: {e}")
            return None
    
    def _map_ruff_code(self, code: str, requested_category: str) -> tuple:
        """Map Ruff error code to severity and category."""
        # First character indicates category
        first_char = code[0] if code else ""
        
        # Map to severity
        severity_map = {
            "F": "low",      # Pyflakes errors
            "E": "medium",   # Pycodestyle errors
            "W": "low",      # Pycodestyle warnings
            "C": "low",      # McCabe complexity
            "B": "medium",   # Bug detection (flake8-bugbear)
            "A": "low",      # Builtin type annotation
            "ANN": "low",    # Annotations
            "ARG": "low",    # Flake8-unused-arguments
            "ASYNC": "low",  # Async-related
            "BLE": "low",    # Blind except
            "COM": "low",    # Commas
            "DTZ": "medium", # Datetime timezone
            "EM": "low",     # Error messages
            "ERA": "low",    # Comma suggestions
            "EXE": "high",   # Security (bandit)
            "FBT": "low",    # Boolean trap
            "ICN": "low",    # Import conventions
            "INP": "low",    # No-pep420
            "ISC": "low",    # Implicit string concatenation
            "LOG": "low",    # Logging
            "N": "low",      # Naming conventions
            "PD": "low",     # Pandas
            "PGH": "low",    # Pygrep-hooks
            "PIE": "low",    # Flake8-pie
            "PL": "low",     # Pylint
            "PT": "low",     # PyTest style
            "PYI": "low",    # Stub files
            "Q": "low",      # Quotes
            "RET": "low",    # Return statements
            "RSE": "low",    # Raise statements
            "RUF": "low",    # Ruff-specific
            "S": "high",     # Security (bandit)
            "SIM": "low",    # Simplify
            "SLF": "low",    # Private member access
            "T": "low",      # Typing
            "TID": "low",    # Tidiness
            "TRY": "low",    # Try statements
            "UP": "low",     # Pyupgrade
            "W": "low",      # Warnings
            "YTT": "low",    # YAML test timeouts
        }
        
        severity = severity_map.get(code, "low")
        if not severity:
            # Try to match by first character
            for key in severity_map:
                if code.startswith(key):
                    severity = severity_map[key]
                    break
        
        # Map to our categories
        category_map = {
            "S": "security",
            "B": "bug",
            "C": "maintainability",  # Complexity
            "PERF": "performance",
            "EXE": "security",  # Exec/security
        }
        
        # Check if code starts with any category prefix
        our_category = requested_category  # Default to requested category
        for prefix, cat in category_map.items():
            if code.startswith(prefix):
                our_category = cat
                break
        
        return severity, our_category
    
    def _generate_title(self, code: str, message: str) -> str:
        """Generate a concise title from code and message."""
        # Use code as base
        title = code.replace("_", " ").title()
        
        # If message is short and descriptive, use the first sentence
        if message and len(message.split(". ")[0]) < 60:
            title = message.split(". ")[0]
        
        return title
    
    def _generate_suggested_fix(self, code: str, message: str) -> str:
        """Generate suggested fix based on Ruff code."""
        fixes = {
            "F401": "Remove unused import.",
            "F403": "Avoid using wildcard imports.",
            "F405": "Name may be undefined due to wildcard import.",
            "F541": "Remove invalid syntax or fix f-string.",
            "E501": "Line too long. Break into multiple lines.",
            "E711": "Use 'is' or 'is not' for None comparisons.",
            "E712": "Use 'is' or 'is not' for True/False comparisons.",
            "E713": "Use 'not in' for membership test.",
            "E722": "Use explicit exception handling with 'except Exception as e:'.",
            "E731": "Use def for named functions instead of lambda assignment.",
            "W291": "Remove trailing whitespace.",
            "W292": "Add newline at end of file.",
            "W293": "Remove trailing whitespace on blank line.",
            "W605": "Escape invalid escape sequences.",
            "C901": "Function is too complex. Refactor into smaller functions.",
            "B007": "Remove unused loop control variable.",
            "B008": "Do not perform function calls in argument defaults.",
            "B009": "Do not call getattr with a constant attribute.",
            "B010": "Do not call setattr with a constant attribute.",
            "S101": "Avoid using assert for data validation.",
            "S102": "Avoid using exec with untrusted input.",
            "S103": "Avoid using pickle with untrusted data.",
            "S104": "Avoid using hardcoded bind addresses.",
            "S105": "Avoid hardcoded password strings.",
            "S106": "Avoid hardcoded password arguments.",
            "S107": "Avoid disabling SSH host key checking.",
            "S108": "Avoid using hardcoded tmp directory.",
            "S110": "Avoid using try-except-pass.",
            "S113": "Avoid using requests without timeout.",
            "S324": "Avoid using hashlib.md5. Use SHA-256 or stronger.",
            "S506": "Avoid using unsafe yaml.load. Use yaml.safe_load.",
            "S508": "Avoid using snmp with insecure versions.",
            "S601": "Avoid using shell=True in subprocess calls.",
            "S602": "Avoid using subprocess with shell=True and user input.",
            "S603": "Avoid using subprocess without shell=False.",
            "S604": "Consider using safer alternatives to subprocess.",
            "S607": "Avoid starting a process with a partial executable path.",
            "S608": "Avoid using os.popen with shell=True.",
            "S609": "Avoid using os.system.",
            "S612": "Avoid using logging.config.listen.",
            "S701": "Avoid using jinja2 templates with autoescape=False.",
        }
        
        return fixes.get(code, f"Review {code} violation: {message}")
    
    async def analyze_multiple_files(
        self,
        files: List[Dict],
        category: str = "style",
    ) -> List[Dict]:
        """
        Analyze multiple Python files using Ruff.
        
        Args:
            files: List of file dictionaries with 'content' and 'filename'
            category: Which category to analyze
            
        Returns:
            Combined findings from all files
        """
        # Create temporary directory for all files
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_dir_path = Path(temp_dir)
            
            # Write all files to temporary directory
            file_paths = []
            for file_data in files:
                filename = file_data.get("filename", "unknown.py")
                content = file_data.get("content", "")
                
                # Create safe filename
                safe_filename = filename.replace("/", "_").replace("\\", "_")
                temp_file_path = temp_dir_path / safe_filename
                
                with open(temp_file_path, "w", encoding="utf-8") as f:
                    f.write(content)
                
                file_paths.append((temp_file_path, filename))
            
            try:
                # Run Ruff on the entire directory
                findings = await self._run_ruff_on_directory(
                    temp_dir_path,
                    file_paths,
                    category,
                )
                
                return findings
                
            except Exception as e:
                raise StaticAnalysisError(f"Ruff directory analysis failed: {e}")
    
    async def _run_ruff_on_directory(
        self,
        directory_path: Path,
        file_paths: List[tuple],
        category: str,
    ) -> List[Dict]:
        """Run Ruff on a directory of files."""
        try:
            # Build command
            cmd = [
                "ruff",
                "check",
                "--output-format", "json",
                str(directory_path),
            ]
            
            # Add category selection
            cmd.extend(self.rule_categories[category])
            
            # Run command with timeout
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            
            try:
                stdout, stderr = await asyncio.wait_for(
                    process.communicate(),
                    timeout=self.timeout * 2,  # Longer timeout for multiple files
                )
            except asyncio.TimeoutError:
                process.kill()
                await process.wait()
                raise StaticAnalysisError("Ruff directory analysis timeout")
            
            # Ruff returns 0 for no issues, 1 for issues found, 2 for error
            if process.returncode == 2:
                stderr_text = stderr.decode("utf-8", errors="ignore")
                raise StaticAnalysisError(f"Ruff error: {stderr_text}")
            
            # Parse results
            output = stdout.decode("utf-8", errors="ignore")
            if not output:
                return []
            
            results = json.loads(output)
            
            # Convert Ruff results to our format
            findings = []
            for result in results:
                # Map temp file path back to original filename
                temp_path = Path(result.get("filename", ""))
                original_filename = None
                
                for temp_file_path, orig_name in file_paths:
                    if temp_file_path == temp_path:
                        original_filename = orig_name
                        break
                
                if original_filename:
                    finding = self._parse_ruff_result(result, original_filename, category)
                    if finding:
                        findings.append(finding)
            
            return findings
            
        except json.JSONDecodeError as e:
            raise StaticAnalysisError(f"Failed to parse Ruff JSON output: {e}")
        except Exception as e:
            raise StaticAnalysisError(f"Ruff directory execution failed: {e}")