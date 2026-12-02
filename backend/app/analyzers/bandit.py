import asyncio
import json
import tempfile
from pathlib import Path
from typing import Dict, List, Optional
import subprocess

from app.config import settings
from app.core.exceptions import StaticAnalysisError


class BanditAnalyzer:
    """Bandit analyzer for Python security issues."""
    
    def __init__(self):
        self.timeout = settings.BANDIT_TIMEOUT
        self.profiles = {
            "security": ["all"],  # All security tests
            "basic": ["B101", "B102", "B103"],  # Basic security checks
            "crypto": ["B3", "B303", "B304", "B305", "B306"],  # Cryptography
            "injection": ["B6", "B601", "B602", "B603", "B604"],  # Injection
            "hardcoded": ["B105", "B106", "B107"],  # Hardcoded secrets
        }
    
    async def analyze(
        self,
        code_content: str,
        file_path: str,
        profile: str = "security",
    ) -> List[Dict]:
        """
        Analyze Python code using Bandit.
        
        Args:
            code_content: The Python code content to analyze
            file_path: The file path (for context)
            profile: Which profile to use (security, basic, crypto, injection, hardcoded)
            
        Returns:
            List of findings from Bandit
        """
        if profile not in self.profiles:
            raise StaticAnalysisError(f"Unknown profile: {profile}")
        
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
            # Run Bandit
            findings = await self._run_bandit(
                temp_file_path,
                file_path,
                profile,
            )
            
            return findings
            
        except Exception as e:
            raise StaticAnalysisError(f"Bandit analysis failed: {e}")
        
        finally:
            # Clean up temporary file
            Path(temp_file_path).unlink(missing_ok=True)
    
    async def _run_bandit(
        self,
        file_path: str,
        original_path: str,
        profile: str,
    ) -> List[Dict]:
        """Run Bandit analysis."""
        try:
            # Build command
            cmd = [
                "bandit",
                "-f", "json",  # JSON output format
                "-r", file_path,  # Recursive (for single file)
            ]
            
            # Add profile tests if specified
            if profile != "security":  # 'security' uses all tests
                tests = self.profiles[profile]
                for test in tests:
                    cmd.extend(["-t", test])
            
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
                raise StaticAnalysisError("Bandit timeout")
            
            if process.returncode not in [0, 1]:
                # Bandit returns 1 when issues are found, which is normal
                stderr_text = stderr.decode("utf-8", errors="ignore")
                raise StaticAnalysisError(f"Bandit error: {stderr_text}")
            
            # Parse results
            output = stdout.decode("utf-8", errors="ignore")
            if not output:
                return []
            
            results = json.loads(output)
            
            # Convert Bandit results to our format
            findings = []
            for result in results.get("results", []):
                finding = self._parse_bandit_result(result, original_path)
                if finding:
                    findings.append(finding)
            
            return findings
            
        except json.JSONDecodeError as e:
            raise StaticAnalysisError(f"Failed to parse Bandit JSON output: {e}")
        except Exception as e:
            raise StaticAnalysisError(f"Bandit execution failed: {e}")
    
    def _parse_bandit_result(
        self,
        result: Dict,
        file_path: str,
    ) -> Optional[Dict]:
        """Parse Bandit result into our finding format."""
        try:
            # Extract relevant information
            test_id = result.get("test_id", "")
            test_name = result.get("test_name", "")
            severity = result.get("issue_severity", "MEDIUM").lower()
            confidence = result.get("issue_confidence", "MEDIUM").lower()
            message = result.get("issue_text", "")
            more_info = result.get("more_info", "")
            
            # Get line number
            line_number = result.get("line_number", 1)
            line_range = result.get("line_range", [line_number])
            
            # Map Bandit severity to our severity levels
            severity_map = {
                "high": "high",
                "medium": "medium",
                "low": "low",
            }
            
            our_severity = severity_map.get(severity, "medium")
            
            # Map confidence
            confidence_map = {
                "high": 0.9,
                "medium": 0.7,
                "low": 0.5,
            }
            
            our_confidence = confidence_map.get(confidence, 0.7)
            
            # Determine category based on test_id
            category = self._determine_category(test_id, test_name)
            
            # Generate title
            title = self._generate_title(test_name, message)
            
            # Generate fingerprint for deduplication
            fingerprint = f"bandit:{test_id}:{file_path}:{line_number}"
            
            return {
                "file_path": file_path,
                "line_number": line_number,
                "end_line": line_range[-1] if line_range else line_number,
                "severity": our_severity,
                "category": category,
                "title": title,
                "description": message,
                "suggested_fix": self._generate_suggested_fix(test_id, test_name),
                "source": "static_analysis",
                "confidence": our_confidence,
                "fingerprint": fingerprint,
                "metadata": {
                    "test_id": test_id,
                    "test_name": test_name,
                    "more_info": more_info,
                    "cwe": self._get_cwe_from_test(test_id),
                },
            }
            
        except Exception as e:
            print(f"Warning: Failed to parse Bandit result: {e}")
            return None
    
    def _determine_category(self, test_id: str, test_name: str) -> str:
        """Determine finding category from test_id and test_name."""
        test_id_lower = test_id.lower()
        test_name_lower = test_name.lower()
        
        # Security categories
        security_keywords = [
            "assert", "exec", "pickle", "yaml", "xml", "tarfile",
            "shell", "subprocess", "eval", "input",
            "hashlib", "crypto", "random", "ssl", "tls",
            "hardcoded", "password", "secret", "token", "key",
            "sql", "nosql", "injection", "xss", "xxe", "csrf",
            "path", "traversal", "directory",
            "request", "urlopen", "urllib",
        ]
        
        if any(keyword in test_id_lower or keyword in test_name_lower 
               for keyword in security_keywords):
            return "security"
        
        # Specific test_id mapping
        security_tests = [
            "B101", "B102", "B103", "B104", "B105", "B106", "B107",
            "B201", "B301", "B302", "B303", "B304", "B305", "B306",
            "B401", "B402", "B403", "B404", "B405", "B406",
            "B501", "B502", "B503", "B504", "B505", "B506",
            "B601", "B602", "B603", "B604", "B605", "B606",
            "B701", "B702",
        ]
        
        if test_id in security_tests:
            return "security"
        
        # Bug categories
        bug_tests = ["B112", "B113"]
        if test_id in bug_tests:
            return "bug"
        
        # Default to maintainability
        return "maintainability"
    
    def _generate_title(self, test_name: str, message: str) -> str:
        """Generate a concise title from test_name and message."""
        # Use test_name as base
        title = test_name.replace("_", " ").title()
        
        # If message is short and descriptive, use it
        if len(message) < 80 and not message.startswith("A "):
            title = message
        
        return title
    
    def _generate_suggested_fix(self, test_id: str, test_name: str) -> str:
        """Generate suggested fix based on test_id."""
        fixes = {
            "B101": "Use assertions only for debugging, not for runtime validation.",
            "B102": "Avoid using exec() with user input. Use safer alternatives.",
            "B103": "Avoid using pickle with untrusted data. Use JSON or other safe formats.",
            "B104": "Avoid using hardcoded bind addresses. Use configuration files.",
            "B105": "Avoid hardcoded password strings. Use environment variables or secrets management.",
            "B106": "Avoid hardcoded password arguments. Use secure input methods.",
            "B107": "Avoid using SSH host key checking disabled.",
            "B201": "Avoid using flask debug mode in production.",
            "B301": "Avoid using pickle module. Use safer serialization formats.",
            "B302": "Avoid using marshal module. It's not secure.",
            "B303": "Avoid using md5 hash function. Use SHA-256 or stronger.",
            "B304": "Avoid using ciphers with insecure modes like CBC.",
            "B305": "Avoid using insecure cipher modes like ECB.",
            "B401": "Consider using a stronger hashing algorithm.",
            "B501": "Consider using a more secure random number generator.",
            "B601": "Avoid using shell=True in subprocess calls.",
            "B602": "Avoid using subprocess with shell=True and user input.",
            "B603": "Avoid using subprocess without shell=False.",
            "B604": "Consider using safer alternatives to subprocess.",
        }
        
        return fixes.get(test_id, "Review the code for security best practices.")
    
    def _get_cwe_from_test(self, test_id: str) -> List[str]:
        """Get CWE IDs associated with a Bandit test."""
        cwe_mapping = {
            "B101": ["CWE-617"],
            "B102": ["CWE-78"],
            "B103": ["CWE-502"],
            "B104": ["CWE-200"],
            "B105": ["CWE-259"],
            "B106": ["CWE-259"],
            "B107": ["CWE-322"],
            "B201": ["CWE-489"],
            "B301": ["CWE-502"],
            "B302": ["CWE-502"],
            "B303": ["CWE-327"],
            "B304": ["CWE-327"],
            "B305": ["CWE-327"],
            "B306": ["CWE-327"],
            "B401": ["CWE-327"],
            "B501": ["CWE-338"],
            "B601": ["CWE-78"],
            "B602": ["CWE-78"],
            "B603": ["CWE-78"],
            "B604": ["CWE-78"],
        }
        
        return cwe_mapping.get(test_id, [])
    
    async def analyze_multiple_files(
        self,
        files: List[Dict],
        profile: str = "security",
    ) -> List[Dict]:
        """
        Analyze multiple Python files using Bandit.
        
        Args:
            files: List of file dictionaries with 'content' and 'filename'
            profile: Which profile to use
            
        Returns:
            Combined findings from all files
        """
        all_findings = []
        
        # Process files sequentially (Bandit works better with individual files)
        for file_data in files:
            try:
                findings = await self.analyze(
                    code_content=file_data.get("content", ""),
                    file_path=file_data.get("filename", ""),
                    profile=profile,
                )
                
                if findings:
                    all_findings.extend(findings)
                    
            except Exception as e:
                print(f"Warning: Bandit analysis failed for {file_data.get('filename')}: {e}")
                continue
        
        return all_findings