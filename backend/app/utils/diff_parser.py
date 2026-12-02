import re
from typing import Dict, List, Optional, Tuple


class DiffParser:
    """Parser for GitHub diff/patch content."""
    
    @staticmethod
    def parse_unified_diff(diff_text: str) -> List[Dict]:
        """
        Parse unified diff format and extract changed hunks.
        
        Args:
            diff_text: The diff/patch text from GitHub
            
        Returns:
            List of dictionaries with hunk information
        """
        if not diff_text:
            return []
        
        hunks = []
        lines = diff_text.split("\n")
        
        current_file = None
        current_hunk = None
        line_number = 0
        
        i = 0
        while i < len(lines):
            line = lines[i]
            
            # File header
            if line.startswith("diff --git"):
                current_file = None
                current_hunk = None
            
            # New file
            elif line.startswith("--- a/"):
                # Old file path
                pass
            elif line.startswith("+++ b/"):
                # New file path
                current_file = line[6:]  # Remove "+++ b/"
                if current_file == "/dev/null":
                    current_file = None  # File was deleted
            
            # Hunk header
            elif line.startswith("@@"):
                if current_file and current_file != "/dev/null":
                    # Parse hunk header: @@ -old_start,old_count +new_start,new_count @@
                    match = re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line)
                    if match:
                        old_start = int(match.group(1))
                        old_count = int(match.group(2) or 1)
                        new_start = int(match.group(3))
                        new_count = int(match.group(4) or 1)
                        
                        current_hunk = {
                            "file": current_file,
                            "old_start": old_start,
                            "old_count": old_count,
                            "new_start": new_start,
                            "new_count": new_count,
                            "lines": [],
                        }
                        hunks.append(current_hunk)
            
            # Hunk content
            elif current_hunk is not None:
                if line.startswith(" "):
                    # Context line (unchanged)
                    current_hunk["lines"].append({
                        "type": "context",
                        "content": line[1:],  # Remove leading space
                        "old_line": old_start,
                        "new_line": new_start,
                    })
                    old_start += 1
                    new_start += 1
                elif line.startswith("-"):
                    # Deletion line
                    current_hunk["lines"].append({
                        "type": "deletion",
                        "content": line[1:],  # Remove leading -
                        "old_line": old_start,
                        "new_line": None,
                    })
                    old_start += 1
                elif line.startswith("+"):
                    # Addition line
                    current_hunk["lines"].append({
                        "type": "addition",
                        "content": line[1:],  # Remove leading +
                        "old_line": None,
                        "new_line": new_start,
                    })
                    new_start += 1
                elif line.startswith("\\"):
                    # No newline at end of file
                    pass
            
            i += 1
        
        return hunks
    
    @staticmethod
    def extract_changed_lines(diff_text: str) -> Dict[str, List[int]]:
        """
        Extract changed line numbers from diff.
        
        Args:
            diff_text: The diff/patch text
            
        Returns:
            Dictionary mapping file paths to lists of changed line numbers
        """
        hunks = DiffParser.parse_unified_diff(diff_text)
        changed_lines = {}
        
        for hunk in hunks:
            file_path = hunk.get("file")
            if not file_path:
                continue
            
            if file_path not in changed_lines:
                changed_lines[file_path] = []
            
            for line_info in hunk.get("lines", []):
                if line_info["type"] == "addition":
                    line_num = line_info["new_line"]
                    if line_num and line_num not in changed_lines[file_path]:
                        changed_lines[file_path].append(line_num)
                elif line_info["type"] == "deletion":
                    line_num = line_info["old_line"]
                    if line_num and line_num not in changed_lines[file_path]:
                        changed_lines[file_path].append(line_num)
        
        # Sort line numbers
        for file_path in changed_lines:
            changed_lines[file_path].sort()
        
        return changed_lines
    
    @staticmethod
    def get_context_around_line(
        content: str,
        line_number: int,
        context_lines: int = 3,
    ) -> Tuple[List[str], List[str], List[str]]:
        """
        Get context around a specific line in file content.
        
        Args:
            content: The file content
            line_number: The target line number (1-indexed)
            context_lines: Number of lines of context before and after
            
        Returns:
            Tuple of (before_context, target_line, after_context)
        """
        lines = content.split("\n")
        
        # Convert to 0-indexed
        target_idx = line_number - 1
        
        if target_idx < 0 or target_idx >= len(lines):
            return [], [], []
        
        # Calculate context boundaries
        start_idx = max(0, target_idx - context_lines)
        end_idx = min(len(lines), target_idx + context_lines + 1)
        
        before = lines[start_idx:target_idx]
        target = [lines[target_idx]] if target_idx < len(lines) else []
        after = lines[target_idx + 1:end_idx]
        
        return before, target, after
    
    @staticmethod
    def parse_github_file_changes(file_changes: List[Dict]) -> Dict:
        """
        Parse GitHub API file changes response.
        
        Args:
            file_changes: List of file change dictionaries from GitHub API
            
        Returns:
            Dictionary with parsed file change information
        """
        parsed_changes = {
            "files": [],
            "total_additions": 0,
            "total_deletions": 0,
            "total_changes": 0,
        }
        
        for file_change in file_changes:
            filename = file_change.get("filename")
            status = file_change.get("status")
            additions = file_change.get("additions", 0)
            deletions = file_change.get("deletions", 0)
            changes = file_change.get("changes", 0)
            patch = file_change.get("patch", "")
            
            # Extract changed line numbers from patch
            changed_lines = DiffParser.extract_changed_lines(patch)
            
            parsed_changes["files"].append({
                "filename": filename,
                "status": status,
                "additions": additions,
                "deletions": deletions,
                "changes": changes,
                "patch": patch,
                "changed_lines": changed_lines.get(filename, []),
            })
            
            parsed_changes["total_additions"] += additions
            parsed_changes["total_deletions"] += deletions
            parsed_changes["total_changes"] += changes
        
        return parsed_changes
    
    @staticmethod
    def filter_relevant_files(
        file_changes: List[Dict],
        supported_extensions: List[str] = None,
        max_file_size: int = 100000,  # 100KB
    ) -> List[Dict]:
        """
        Filter file changes to only relevant files for analysis.
        
        Args:
            file_changes: List of file change dictionaries
            supported_extensions: List of supported file extensions
            max_file_size: Maximum file size in bytes
            
        Returns:
            Filtered list of file changes
        """
        if supported_extensions is None:
            supported_extensions = [".py", ".js", ".ts", ".java", ".go", ".rb", ".php"]
        
        relevant_files = []
        
        for file_change in file_changes:
            filename = file_change.get("filename", "")
            
            # Skip deleted files
            if file_change.get("status") == "removed":
                continue
            
            # Skip binary files
            if file_change.get("binary", False):
                continue
            
            # Skip large files
            if file_change.get("changes", 0) > max_file_size:
                continue
            
            # Check file extension
            if any(filename.endswith(ext) for ext in supported_extensions):
                relevant_files.append(file_change)
        
        return relevant_files
    
    @staticmethod
    def calculate_diff_complexity(patch: str) -> float:
        """
        Calculate complexity score for a diff.
        
        Args:
            patch: The diff/patch text
            
        Returns:
            Complexity score (higher = more complex)
        """
        if not patch:
            return 0.0
        
        lines = patch.split("\n")
        
        # Count different types of changes
        additions = 0
        deletions = 0
        context = 0
        
        for line in lines:
            if line.startswith("+"):
                additions += 1
            elif line.startswith("-"):
                deletions += 1
            elif line.startswith(" "):
                context += 1
        
        total_lines = additions + deletions + context
        
        if total_lines == 0:
            return 0.0
        
        # Complexity formula: more changes = more complex
        # Weight additions more heavily than deletions
        complexity = (additions * 1.5 + deletions) / total_lines
        
        # Adjust for size (larger diffs are more complex)
        size_factor = min(total_lines / 100, 2.0)  # Cap at 2x
        
        return complexity * size_factor