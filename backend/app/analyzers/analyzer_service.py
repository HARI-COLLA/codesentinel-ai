import asyncio
from typing import Dict, List, Optional, Set
from datetime import datetime

from app.analyzers.semgrep import SemgrepAnalyzer
from app.analyzers.bandit import BanditAnalyzer
from app.analyzers.ruff import RuffAnalyzer
from app.core.exceptions import StaticAnalysisError
from app.utils.diff_parser import DiffParser


class AnalyzerService:
    """Service for orchestrating static code analysis."""
    
    def __init__(self):
        self.semgrep = SemgrepAnalyzer()
        self.bandit = BanditAnalyzer()
        self.ruff = RuffAnalyzer()
        self.diff_parser = DiffParser()
    
    async def analyze_code(
        self,
        code_content: str,
        file_path: str,
        analysis_config: Optional[Dict] = None,
    ) -> List[Dict]:
        """
        Analyze code using all configured analyzers.
        
        Args:
            code_content: The code content to analyze
            file_path: The file path (for context)
            analysis_config: Configuration for which analyzers to run
            
        Returns:
            Combined findings from all analyzers
        """
        if analysis_config is None:
            analysis_config = {
                "semgrep": True,
                "bandit": True,
                "ruff": True,
            }
        
        all_findings = []
        
        # Run analyzers in parallel
        tasks = []
        
        if analysis_config.get("semgrep", True):
            tasks.append(self._run_semgrep(code_content, file_path))
        
        if analysis_config.get("bandit", True):
            tasks.append(self._run_bandit(code_content, file_path))
        
        if analysis_config.get("ruff", True):
            tasks.append(self._run_ruff(code_content, file_path))
        
        # Wait for all analyses to complete
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Combine results and handle exceptions
        for result in results:
            if isinstance(result, Exception):
                print(f"Warning: Analyzer failed: {result}")
                continue
            
            if result:
                all_findings.extend(result)
        
        # Deduplicate findings
        deduplicated_findings = self._deduplicate_findings(all_findings)
        
        return deduplicated_findings
    
    async def analyze_multiple_files(
        self,
        files: List[Dict],
        analysis_config: Optional[Dict] = None,
    ) -> List[Dict]:
        """
        Analyze multiple files using all configured analyzers.
        
        Args:
            files: List of file dictionaries with 'content' and 'filename'
            analysis_config: Configuration for which analyzers to run
            
        Returns:
            Combined findings from all files and analyzers
        """
        if analysis_config is None:
            analysis_config = {
                "semgrep": True,
                "bandit": True,
                "ruff": True,
            }
        
        all_findings = []
        
        # Run analyzers in parallel for each file
        tasks = []
        for file_data in files:
            task = self.analyze_code(
                code_content=file_data.get("content", ""),
                file_path=file_data.get("filename", ""),
                analysis_config=analysis_config,
            )
            tasks.append(task)
        
        # Wait for all analyses to complete
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Combine results and handle exceptions
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                filename = files[i].get("filename", "unknown")
                print(f"Warning: Analysis failed for {filename}: {result}")
                continue
            
            if result:
                all_findings.extend(result)
        
        # Deduplicate findings across all files
        deduplicated_findings = self._deduplicate_findings(all_findings)
        
        return deduplicated_findings
    
    async def analyze_pull_request(
        self,
        file_changes: List[Dict],
        analysis_config: Optional[Dict] = None,
    ) -> Dict:
        """
        Analyze files from a pull request.
        
        Args:
            file_changes: List of file change dictionaries from GitHub API
            analysis_config: Configuration for which analyzers to run
            
        Returns:
            Dictionary with analysis results and statistics
        """
        start_time = datetime.utcnow()
        
        # Parse file changes
        parsed_changes = self.diff_parser.parse_github_file_changes(file_changes)
        
        # Filter for relevant files (Python files for now)
        python_files = self.diff_parser.filter_relevant_files(
            parsed_changes["files"],
            supported_extensions=[".py"],
        )
        
        if not python_files:
            return {
                "status": "completed",
                "message": "No Python files to analyze",
                "statistics": {
                    "total_files": 0,
                    "files_analyzed": 0,
                    "findings_count": 0,
                    "analysis_time": 0,
                },
                "findings": [],
            }
        
        print(f"📊 Analyzing {len(python_files)} Python files from PR")
        
        # We need file content for analysis, but file_changes only has patches
        # In a real implementation, we would fetch file content from GitHub
        # For now, we'll analyze the patches if they exist
        
        file_contents = []
        for file_change in python_files:
            patch = file_change.get("patch", "")
            filename = file_change.get("filename", "")
            
            if patch:
                # Extract code from patch for analysis
                # This is simplified - in reality we'd get full file content
                file_contents.append({
                    "filename": filename,
                    "content": self._extract_code_from_patch(patch),
                    "metadata": {
                        "status": file_change.get("status"),
                        "additions": file_change.get("additions", 0),
                        "deletions": file_change.get("deletions", 0),
                    },
                })
        
        # Analyze files
        findings = await self.analyze_multiple_files(file_contents, analysis_config)
        
        end_time = datetime.utcnow()
        analysis_time = (end_time - start_time).total_seconds()
        
        # Calculate statistics
        stats = self._calculate_statistics(findings, python_files, analysis_time)
        
        return {
            "status": "completed",
            "message": f"Analyzed {len(python_files)} files",
            "statistics": stats,
            "findings": findings,
        }
    
    async def _run_semgrep(
        self,
        code_content: str,
        file_path: str,
    ) -> List[Dict]:
        """Run Semgrep analysis."""
        try:
            # Run with multiple rulesets
            all_findings = []
            
            # Security analysis
            security_findings = await self.semgrep.analyze(
                code_content=code_content,
                file_path=file_path,
                ruleset="security",
            )
            
            # Best practices
            best_practices_findings = await self.semgrep.analyze(
                code_content=code_content,
                file_path=file_path,
                ruleset="best-practices",
            )
            
            # Performance
            performance_findings = await self.semgrep.analyze(
                code_content=code_content,
                file_path=file_path,
                ruleset="performance",
            )
            
            all_findings.extend(security_findings)
            all_findings.extend(best_practices_findings)
            all_findings.extend(performance_findings)
            
            return all_findings
            
        except Exception as e:
            raise StaticAnalysisError(f"Semgrep analysis failed: {e}")
    
    async def _run_bandit(
        self,
        code_content: str,
        file_path: str,
    ) -> List[Dict]:
        """Run Bandit analysis."""
        try:
            # Run with security profile (most comprehensive)
            findings = await self.bandit.analyze(
                code_content=code_content,
                file_path=file_path,
                profile="security",
            )
            
            return findings
            
        except Exception as e:
            raise StaticAnalysisError(f"Bandit analysis failed: {e}")
    
    async def _run_ruff(
        self,
        code_content: str,
        file_path: str,
    ) -> List[Dict]:
        """Run Ruff analysis."""
        try:
            # Run with multiple categories
            all_findings = []
            
            # Style analysis
            style_findings = await self.ruff.analyze(
                code_content=code_content,
                file_path=file_path,
                category="style",
            )
            
            # Security analysis
            security_findings = await self.ruff.analyze(
                code_content=code_content,
                file_path=file_path,
                category="security",
            )
            
            # Bug detection
            bug_findings = await self.ruff.analyze(
                code_content=code_content,
                file_path=file_path,
                category="bug",
            )
            
            all_findings.extend(style_findings)
            all_findings.extend(security_findings)
            all_findings.extend(bug_findings)
            
            return all_findings
            
        except Exception as e:
            raise StaticAnalysisError(f"Ruff analysis failed: {e}")
    
    def _deduplicate_findings(self, findings: List[Dict]) -> List[Dict]:
        """Deduplicate findings based on fingerprint."""
        seen_fingerprints: Set[str] = set()
        deduplicated = []
        
        for finding in findings:
            fingerprint = finding.get("fingerprint", "")
            
            if not fingerprint:
                # Generate a fingerprint if missing
                fingerprint = self._generate_fingerprint(finding)
                finding["fingerprint"] = fingerprint
            
            if fingerprint not in seen_fingerprints:
                seen_fingerprints.add(fingerprint)
                deduplicated.append(finding)
            else:
                # Merge metadata from duplicate finding
                pass  # For now, just skip duplicates
        
        return deduplicated
    
    def _generate_fingerprint(self, finding: Dict) -> str:
        """Generate fingerprint for a finding."""
        file_path = finding.get("file_path", "")
        line_number = finding.get("line_number", 0)
        title = finding.get("title", "")
        
        # Create a simple fingerprint
        return f"{file_path}:{line_number}:{hash(title) % 10000}"
    
    def _extract_code_from_patch(self, patch: str) -> str:
        """Extract code from a git patch for analysis."""
        if not patch:
            return ""
        
        lines = patch.split("\n")
        code_lines = []
        
        for line in lines:
            if line.startswith("+"):
                # Added line
                code_lines.append(line[1:])
            elif line.startswith(" "):
                # Context line
                code_lines.append(line[1:])
        
        return "\n".join(code_lines)
    
    def _calculate_statistics(
        self,
        findings: List[Dict],
        files_analyzed: List[Dict],
        analysis_time: float,
    ) -> Dict:
        """Calculate analysis statistics."""
        # Count by severity
        severity_counts = {
            "critical": 0,
            "high": 0,
            "medium": 0,
            "low": 0,
            "informational": 0,
        }
        
        # Count by category
        category_counts = {
            "security": 0,
            "bug": 0,
            "performance": 0,
            "maintainability": 0,
            "style": 0,
            "reliability": 0,
        }
        
        # Count by source
        source_counts = {
            "static_analysis": 0,
            "ai_analysis": 0,
        }
        
        for finding in findings:
            severity = finding.get("severity", "medium")
            category = finding.get("category", "maintainability")
            source = finding.get("source", "static_analysis")
            
            if severity in severity_counts:
                severity_counts[severity] += 1
            
            if category in category_counts:
                category_counts[category] += 1
            
            if source in source_counts:
                source_counts[source] += 1
        
        # Files with findings
        files_with_findings = set()
        for finding in findings:
            file_path = finding.get("file_path", "")
            if file_path:
                files_with_findings.add(file_path)
        
        return {
            "total_files": len(files_analyzed),
            "files_with_findings": len(files_with_findings),
            "findings_count": len(findings),
            "analysis_time_seconds": round(analysis_time, 2),
            "findings_per_file": round(len(findings) / len(files_analyzed), 2) if files_analyzed else 0,
            "severity_distribution": severity_counts,
            "category_distribution": category_counts,
            "source_distribution": source_counts,
        }
    
    def generate_summary_report(self, analysis_results: Dict) -> str:
        """Generate a human-readable summary report."""
        stats = analysis_results.get("statistics", {})
        findings = analysis_results.get("findings", [])
        
        summary = []
        summary.append("# Code Analysis Summary")
        summary.append("")
        
        # Statistics
        summary.append("## Statistics")
        summary.append(f"- **Files Analyzed**: {stats.get('total_files', 0)}")
        summary.append(f"- **Files with Findings**: {stats.get('files_with_findings', 0)}")
        summary.append(f"- **Total Findings**: {stats.get('findings_count', 0)}")
        summary.append(f"- **Analysis Time**: {stats.get('analysis_time_seconds', 0)} seconds")
        summary.append("")
        
        # Severity breakdown
        severity_dist = stats.get('severity_distribution', {})
        summary.append("## Severity Breakdown")
        for severity, count in severity_dist.items():
            if count > 0:
                summary.append(f"- **{severity.title()}**: {count}")
        summary.append("")
        
        # Category breakdown
        category_dist = stats.get('category_distribution', {})
        summary.append("## Category Breakdown")
        for category, count in category_dist.items():
            if count > 0:
                summary.append(f"- **{category.title()}**: {count}")
        summary.append("")
        
        # Top findings
        if findings:
            summary.append("## Top Findings")
            summary.append("")
            
            # Sort by severity (critical to informational)
            severity_order = {"critical": 0, "high": 1, "medium": 2, "low": 3, "informational": 4}
            sorted_findings = sorted(
                findings,
                key=lambda x: severity_order.get(x.get("severity", "medium"), 2)
            )
            
            for i, finding in enumerate(sorted_findings[:10]):  # Top 10
                severity = finding.get("severity", "medium").upper()
                title = finding.get("title", "")
                file_path = finding.get("file_path", "")
                line = finding.get("line_number", 0)
                
                summary.append(f"{i+1}. **[{severity}]** {title}")
                summary.append(f"   - File: `{file_path}:{line}`")
                summary.append(f"   - Category: {finding.get('category', '').title()}")
                summary.append("")
        
        return "\n".join(summary)