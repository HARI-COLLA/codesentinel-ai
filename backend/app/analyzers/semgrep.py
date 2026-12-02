import asyncio
import json
import tempfile
from pathlib import Path
from typing import Dict, List, Optional
import subprocess

from app.config import settings
from app.core.exceptions import StaticAnalysisError


class SemgrepAnalyzer:
    """Semgrep analyzer for security vulnerability detection."""
    
    def __init__(self):
        self.timeout = settings.SEMGREP_TIMEOUT
        self.rules = {
            "security": [
                "p/python",
                "p/security-audit",
            ],
            "best-practices": [
                "p/python",
                "p/flask",
            ],
            "performance": [
                "p/python",
            ],
        }
    
    async def analyze(
        self,
        code_content: str,
        file_path: str,
        ruleset: str = "security",
    ) -> List[Dict]:
        """
        Analyze code using Semgrep.
        
        Args:
            code_content: The code content to analyze
            file_path: The file path (for context)
            ruleset: Which ruleset to use (security, best-practices, performance)
            
        Returns:
            List of findings from Semgrep
        """
        if ruleset not in self.rules:
            raise StaticAnalysisError(f"Unknown ruleset: {ruleset}")
        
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
            # Run Semgrep
            rules_to_use = self.rules[ruleset]
            findings = []
            
            for rule in rules_to_use:
                rule_findings = await self._run_semgrep_rule(
                    temp_file_path,
                    file_path,
                    rule,
                )
                findings.extend(rule_findings)
            
            return findings
            
        except Exception as e:
            raise StaticAnalysisError(f"Semgrep analysis failed: {e}")
        
        finally:
            # Clean up temporary file
            Path(temp_file_path).unlink(missing_ok=True)
    
    async def _run_semgrep_rule(
        self,
        file_path: str,
        original_path: str,
        rule: str,
    ) -> List[Dict]:
        """Run a specific Semgrep rule."""
        try:
            # Build command
            cmd = [
                "semgrep",
                "--config", rule,
                "--json",
                file_path,
            ]
            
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
                raise StaticAnalysisError(f"Semgrep timeout for rule: {rule}")
            
            if process.returncode != 0 and process.returncode != 1:
                # Semgrep returns 1 when findings are found, which is normal
                stderr_text = stderr.decode("utf-8", errors="ignore")
                raise StaticAnalysisError(f"Semgrep error: {stderr_text}")
            
            # Parse results
            output = stdout.decode("utf-8", errors="ignore")
            if not output:
                return []
            
            results = json.loads(output)
            
            # Convert Semgrep results to our format
            findings = []
            for result in results.get("results", []):
                finding = self._parse_semgrep_result(result, original_path)
                if finding:
                    findings.append(finding)
            
            return findings
            
        except json.JSONDecodeError as e:
            raise StaticAnalysisError(f"Failed to parse Semgrep JSON output: {e}")
        except Exception as e:
            raise StaticAnalysisError(f"Semgrep execution failed: {e}")
    
    def _parse_semgrep_result(
        self,
        result: Dict,
        file_path: str,
    ) -> Optional[Dict]:
        """Parse Semgrep result into our finding format."""
        try:
            # Extract relevant information
            check_id = result.get("check_id", "")
            severity = (result.get("extra") or {}).get("severity", "MEDIUM").lower()
            message = (result.get("extra") or {}).get("message", "")
            metadata = (result.get("extra") or {}).get("metadata", {})
            
            # Get line number
            start_line = (result.get("start") or {}).get("line", 1)
            end_line = (result.get("end") or {}).get("line", start_line)
            
            # Map Semgrep severity to our severity levels
            severity_map = {
                "error": "high",
                "warning": "medium",
                "info": "low",
            }
            
            our_severity = severity_map.get(severity, "medium")
            
            # Determine category based on check_id
            category = self._determine_category(check_id, metadata)
            
            # Generate fingerprint for deduplication
            fingerprint = f"semgrep:{check_id}:{file_path}:{start_line}"
            
            return {
                "file_path": file_path,
                "line_number": start_line,
                "end_line": end_line,
                "severity": our_severity,
                "category": category,
                "title": self._generate_title(check_id, message),
                "description": message,
                "suggested_fix": metadata.get("fix", ""),
                "source": "static_analysis",
                "confidence": 0.9,  # Semgrep findings are usually reliable
                "fingerprint": fingerprint,
                "metadata": {
                    "check_id": check_id,
                    "rule_url": metadata.get("references", [""])[0] if metadata.get("references") else "",
                    "cwe": metadata.get("cwe", []),
                    "owasp": metadata.get("owasp", []),
                },
            }
            
        except Exception as e:
            print(f"Warning: Failed to parse Semgrep result: {e}")
            return None
    
    def _determine_category(self, check_id: str, metadata: Dict) -> str:
        """Determine finding category from check_id and metadata."""
        check_id_lower = check_id.lower()
        
        # Security categories
        security_keywords = [
            "injection", "xss", "sql", "xpath", "command",
            "auth", "authentication", "authorization",
            "crypto", "encryption", "hash",
            "deserialization", "pickle",
            "path", "traversal",
            "ssrf", "csrf", "xxe",
            "race", "condition",
            "hardcoded", "secret", "password",
        ]
        
        if any(keyword in check_id_lower for keyword in security_keywords):
            return "security"
        
        # Check metadata for CWE categories
        cwe_list = metadata.get("cwe", [])
        if cwe_list:
            # Map CWE to categories
            security_cwes = ["CWE-78", "CWE-79", "CWE-89", "CWE-90", "CWE-113", "CWE-134", "CWE-200"]
            if any(cwe in security_cwes for cwe in cwe_list):
                return "security"
        
        # Performance categories
        performance_keywords = ["performance", "slow", "optimization", "complexity"]
        if any(keyword in check_id_lower for keyword in performance_keywords):
            return "performance"
        
        # Bug categories
        bug_keywords = ["bug", "error", "exception", "null", "none"]
        if any(keyword in check_id_lower for keyword in bug_keywords):
            return "bug"
        
        # Default to maintainability
        return "maintainability"
    
    def _generate_title(self, check_id: str, message: str) -> str:
        """Generate a concise title from check_id and message."""
        # Use check_id as base
        title = check_id.split(".")[-1].replace("-", " ").replace("_", " ")
        
        # Capitalize and clean up
        title = " ".join(word.capitalize() for word in title.split())
        
        # If message is short, use it
        if len(message) < 60:
            title = message
        
        return title
    
    async def analyze_multiple_files(
        self,
        files: List[Dict],
        ruleset: str = "security",
    ) -> List[Dict]:
        """
        Analyze multiple files using Semgrep.
        
        Args:
            files: List of file dictionaries with 'content' and 'filename'
            ruleset: Which ruleset to use
            
        Returns:
            Combined findings from all files
        """
        all_findings = []
        
        # Process files in parallel
        tasks = []
        for file_data in files:
            task = self.analyze(
                code_content=file_data.get("content", ""),
                file_path=file_data.get("filename", ""),
                ruleset=ruleset,
            )
            tasks.append(task)
        
        # Wait for all analyses to complete
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Combine results
        for result in results:
            if isinstance(result, Exception):
                print(f"Warning: Semgrep analysis failed: {result}")
                continue
            
            if result:
                all_findings.extend(result)
        
        return all_findings