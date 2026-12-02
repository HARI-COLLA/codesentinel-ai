"""
AI Response Parser and Validator for CodeSentinel AI.

This module handles parsing, validating, and normalizing LLM responses for code review.
Ensures consistent output format and validates against expected schemas.
"""

import json
import re
from typing import Dict, List, Optional, Any, Union, Tuple
from dataclasses import asdict
from enum import Enum

from app.core.exceptions import ValidationError
from app.ai.prompts import (
    CodeIssueCategory,
    SecuritySeverity,
)
from app.ai.llm_client import LLMResponse


class ResponseParser:
    """Parser for LLM responses with validation."""
    
    @staticmethod
    def extract_json_from_response(text: str) -> Dict[str, Any]:
        """
        Extract JSON from LLM response text.
        Handles cases where response includes additional text or markdown.
        """
        if not text:
            raise ValidationError("Empty response received")
        
        # Try to parse as pure JSON first
        try:
            return json.loads(text.strip())
        except json.JSONDecodeError:
            pass
        
        # Try to extract JSON from markdown code blocks
        json_patterns = [
            r'```json\s*(.*?)\s*```',  # ```json ... ```
            r'```\s*(.*?)\s*```',      # ``` ... ```
            r'```.*?\n(.*?)\n```',     # ```lang ... ```
        ]
        
        for pattern in json_patterns:
            matches = re.findall(pattern, text, re.DOTALL)
            for match in matches:
                try:
                    return json.loads(match.strip())
                except json.JSONDecodeError:
                    continue
        
        # Try to find JSON object/array in text
        json_regex = r'(\{.*\}|\[.*\])'
        matches = re.findall(json_regex, text, re.DOTALL)
        
        for match in matches:
            # Clean up potential trailing commas
            cleaned = re.sub(r',\s*}', '}', match)
            cleaned = re.sub(r',\s*]', ']', cleaned)
            
            try:
                return json.loads(cleaned)
            except json.JSONDecodeError:
                continue
        
        # If no JSON found, try to reconstruct from structured text
        return ResponseParser._parse_unstructured_response(text)
    
    @staticmethod
    def _parse_unstructured_response(text: str) -> Dict[str, Any]:
        """Parse unstructured text response into structured format."""
        # This is a fallback for when LLM doesn't follow JSON format
        issues = []
        summary = {
            "overall_assessment": "",
            "security_risks": "",
            "performance_impact": "",
            "maintainability": "",
            "suggested_actions": [],
            "estimated_time_to_fix": 0,
        }
        positive_feedback = []
        
        # Try to extract issues using pattern matching
        lines = text.split('\n')
        
        current_issue = None
        in_issue_block = False
        
        for line in lines:
            line = line.strip()
            
            # Look for issue indicators
            if re.match(r'^(Issue|Finding|Problem|Bug|Vulnerability):', line, re.I):
                if current_issue:
                    issues.append(current_issue)
                
                # Extract basic info
                severity = "medium"
                if re.search(r'(critical|high|urgent)', line, re.I):
                    severity = "high"
                elif re.search(r'(low|minor|trivial)', line, re.I):
                    severity = "low"
                elif re.search(r'(info|suggestion|tip)', line, re.I):
                    severity = "info"
                
                current_issue = {
                    "category": "code_smell",
                    "severity": severity,
                    "title": line.split(':', 1)[1].strip() if ':' in line else line,
                    "description": "",
                    "file_path": "",
                    "line_start": 0,
                    "line_end": 0,
                    "code_snippet": "",
                    "suggestion": "",
                    "confidence": 0.7,
                    "rule_id": "",
                    "references": [],
                }
                in_issue_block = True
            
            # Look for summary sections
            elif re.match(r'^(Summary|Overall|Assessment):', line, re.I):
                if ':' in line:
                    summary["overall_assessment"] = line.split(':', 1)[1].strip()
                in_issue_block = False
            
            # Look for positive feedback
            elif re.match(r'^(Good|Positive|Well done|Nice):', line, re.I):
                if ':' in line:
                    positive_feedback.append(line.split(':', 1)[1].strip())
                in_issue_block = False
            
            # Accumulate description for current issue
            elif in_issue_block and current_issue and line:
                if not current_issue["description"]:
                    current_issue["description"] = line
                else:
                    current_issue["description"] += " " + line
        
        # Add the last issue if exists
        if current_issue:
            issues.append(current_issue)
        
        return {
            "issues": issues,
            "summary": summary,
            "positive_feedback": positive_feedback,
            "meta": {
                "model_used": "unknown",
                "review_time_seconds": 0,
                "tokens_used": 0,
                "parser_used": "fallback_unstructured",
            }
        }
    
    @staticmethod
    def validate_response_structure(response: Dict[str, Any]) -> List[str]:
        """Validate response structure and return list of validation errors."""
        errors = []
        
        # Check required top-level keys
        required_keys = ["issues", "summary"]
        for key in required_keys:
            if key not in response:
                errors.append(f"Missing required key: {key}")
        
        # Validate issues array
        if "issues" in response:
            if not isinstance(response["issues"], list):
                errors.append("'issues' must be an array")
            else:
                for i, issue in enumerate(response["issues"]):
                    if not isinstance(issue, dict):
                        errors.append(f"Issue {i} must be an object")
                    else:
                        errors.extend(
                            ResponseParser._validate_issue_structure(issue, i)
                        )
        
        # Validate summary
        if "summary" in response and isinstance(response["summary"], dict):
            required_summary_keys = ["overall_assessment", "suggested_actions"]
            for key in required_summary_keys:
                if key not in response["summary"]:
                    errors.append(f"Summary missing required key: {key}")
            
            # Validate suggested_actions is a list
            if ("suggested_actions" in response["summary"] and 
                not isinstance(response["summary"]["suggested_actions"], list)):
                errors.append("'suggested_actions' must be an array")
        
        # Validate positive_feedback if present
        if ("positive_feedback" in response and 
            not isinstance(response["positive_feedback"], list)):
            errors.append("'positive_feedback' must be an array")
        
        return errors
    
    @staticmethod
    def _validate_issue_structure(issue: Dict[str, Any], index: int) -> List[str]:
        """Validate individual issue structure."""
        errors = []
        
        # Required fields
        required_fields = ["category", "severity", "title", "description"]
        for field in required_fields:
            if field not in issue:
                errors.append(f"Issue {index} missing required field: {field}")
        
        # Validate category
        if "category" in issue:
            valid_categories = [cat.value for cat in CodeIssueCategory]
            if issue["category"] not in valid_categories:
                errors.append(
                    f"Issue {index} has invalid category: {issue['category']}. "
                    f"Valid values: {valid_categories}"
                )
        
        # Validate severity
        if "severity" in issue:
            valid_severities = [sev.value for sev in SecuritySeverity]
            if issue["severity"] not in valid_severities:
                errors.append(
                    f"Issue {index} has invalid severity: {issue['severity']}. "
                    f"Valid values: {valid_severities}"
                )
        
        # Validate numeric fields
        numeric_fields = ["line_start", "line_end", "confidence"]
        for field in numeric_fields:
            if field in issue and not isinstance(issue[field], (int, float)):
                errors.append(f"Issue {index} field '{field}' must be a number")
        
        # Validate line_start <= line_end if both present
        if ("line_start" in issue and "line_end" in issue and 
            isinstance(issue["line_start"], (int, float)) and 
            isinstance(issue["line_end"], (int, float))):
            if issue["line_start"] > issue["line_end"]:
                errors.append(
                    f"Issue {index}: line_start ({issue['line_start']}) cannot be "
                    f"greater than line_end ({issue['line_end']})"
                )
        
        # Validate confidence range
        if "confidence" in issue and isinstance(issue["confidence"], (int, float)):
            if not 0 <= issue["confidence"] <= 1:
                errors.append(
                    f"Issue {index}: confidence must be between 0 and 1, got {issue['confidence']}"
                )
        
        return errors
    
    @staticmethod
    def normalize_response(
        raw_response: Dict[str, Any],
        llm_response: Optional[LLMResponse] = None,
    ) -> Dict[str, Any]:
        """Normalize response structure and add metadata."""
        
        # Start with the raw response
        normalized = raw_response.copy()
        
        # Ensure all required fields exist
        if "issues" not in normalized:
            normalized["issues"] = []
        
        if "summary" not in normalized:
            normalized["summary"] = {
                "overall_assessment": "",
                "security_risks": "",
                "performance_impact": "",
                "maintainability": "",
                "suggested_actions": [],
                "estimated_time_to_fix": 0,
            }
        
        if "positive_feedback" not in normalized:
            normalized["positive_feedback"] = []
        
        # Normalize each issue
        normalized_issues = []
        for issue in normalized["issues"]:
            normalized_issue = ResponseParser._normalize_issue(issue)
            normalized_issues.append(normalized_issue)
        
        normalized["issues"] = normalized_issues
        
        # Add metadata
        if "meta" not in normalized:
            normalized["meta"] = {}
        
        if llm_response:
            normalized["meta"].update({
                "model_used": llm_response.model,
                "provider": llm_response.provider.value,
                "review_time_seconds": llm_response.processing_time,
                "input_tokens": llm_response.input_tokens,
                "output_tokens": llm_response.output_tokens,
                "total_tokens": llm_response.total_tokens,
                "cost_estimate": llm_response.cost_estimate,
            })
        
        # Add parser metadata
        normalized["meta"]["parser_version"] = "1.0"
        normalized["meta"]["normalized_at"] = "timestamp_placeholder"  # Will be set by caller
        
        return normalized
    
    @staticmethod
    def _normalize_issue(issue: Dict[str, Any]) -> Dict[str, Any]:
        """Normalize individual issue structure."""
        normalized = {
            "category": issue.get("category", "code_smell"),
            "severity": issue.get("severity", "medium"),
            "title": issue.get("title", ""),
            "description": issue.get("description", ""),
            "file_path": issue.get("file_path", ""),
            "line_start": int(issue.get("line_start", 0)),
            "line_end": int(issue.get("line_end", 0)),
            "code_snippet": issue.get("code_snippet", ""),
            "suggestion": issue.get("suggestion", ""),
            "confidence": float(issue.get("confidence", 0.8)),
            "rule_id": issue.get("rule_id", ""),
            "references": issue.get("references", []),
            "issue_id": issue.get("issue_id", ""),  # Will be generated later
        }
        
        # Ensure references is a list
        if not isinstance(normalized["references"], list):
            normalized["references"] = [normalized["references"]] if normalized["references"] else []
        
        # Clean up strings
        for key in ["title", "description", "code_snippet", "suggestion"]:
            if isinstance(normalized[key], str):
                normalized[key] = normalized[key].strip()
        
        return normalized
    
    @staticmethod
    def deduplicate_issues(issues: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Remove duplicate issues based on content similarity."""
        if not issues:
            return []
        
        # Group issues by file and line range
        issues_by_location = {}
        
        for issue in issues:
            location_key = (
                issue.get("file_path", ""),
                issue.get("line_start", 0),
                issue.get("line_end", 0),
                issue.get("category", ""),
            )
            
            if location_key not in issues_by_location:
                issues_by_location[location_key] = []
            
            issues_by_location[location_key].append(issue)
        
        # Select the best issue from each location group
        deduplicated = []
        
        for location, issue_group in issues_by_location.items():
            if len(issue_group) == 1:
                deduplicated.append(issue_group[0])
                continue
            
            # Prefer issues with higher confidence and more detail
            best_issue = max(
                issue_group,
                key=lambda x: (
                    float(x.get("confidence", 0)),
                    len(x.get("description", "")),
                    len(x.get("suggestion", "")),
                )
            )
            
            # Merge references from all issues in the group
            all_references = []
            for issue in issue_group:
                references = issue.get("references", [])
                if isinstance(references, list):
                    all_references.extend(references)
            
            best_issue["references"] = list(set(all_references))  # Remove duplicates
            deduplicated.append(best_issue)
        
        return deduplicated
    
    @staticmethod
    def calculate_review_metrics(
        issues: List[Dict[str, Any]],
        summary: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Calculate metrics from review results."""
        
        # Count issues by severity
        severity_counts = {
            "critical": 0,
            "high": 0,
            "medium": 0,
            "low": 0,
            "info": 0,
        }
        
        # Count issues by category
        category_counts = {}
        
        for issue in issues:
            severity = issue.get("severity", "info")
            if severity in severity_counts:
                severity_counts[severity] += 1
            
            category = issue.get("category", "unknown")
            category_counts[category] = category_counts.get(category, 0) + 1
        
        # Calculate overall scores
        total_issues = len(issues)
        
        # Weighted score based on severity
        severity_weights = {
            "critical": 10,
            "high": 5,
            "medium": 2,
            "low": 1,
            "info": 0.5,
        }
        
        weighted_score = sum(
            severity_counts[sev] * severity_weights[sev]
            for sev in severity_counts
        )
        
        # Normalize score (0-100 scale, lower is better)
        if total_issues > 0:
            normalized_score = max(0, 100 - min(weighted_score * 2, 100))
        else:
            normalized_score = 100
        
        # Risk level based on critical/high issues
        critical_high_count = severity_counts["critical"] + severity_counts["high"]
        
        if critical_high_count > 3:
            risk_level = "critical"
        elif critical_high_count > 0:
            risk_level = "high"
        elif severity_counts["medium"] > 5:
            risk_level = "medium"
        elif total_issues > 10:
            risk_level = "low"
        else:
            risk_level = "low"
        
        metrics = {
            "total_issues": total_issues,
            "severity_distribution": severity_counts,
            "category_distribution": category_counts,
            "quality_score": round(normalized_score, 2),
            "risk_level": risk_level,
            "estimated_fix_time": summary.get("estimated_time_to_fix", 0),
            "has_security_issues": severity_counts["critical"] > 0 or severity_counts["high"] > 0,
            "has_performance_issues": "performance" in category_counts,
            "has_maintainability_issues": "maintainability" in category_counts or "code_smell" in category_counts,
        }
        
        return metrics
    
    @staticmethod
    def merge_reviews(
        reviews: List[Dict[str, Any]],
        strategy: str = "union",
    ) -> Dict[str, Any]:
        """Merge multiple review results into one."""
        if not reviews:
            return {
                "issues": [],
                "summary": {"overall_assessment": "No reviews to merge"},
                "positive_feedback": [],
                "meta": {"merged_from": 0},
            }
        
        if len(reviews) == 1:
            merged = reviews[0].copy()
            merged["meta"]["merged_from"] = 1
            return merged
        
        # Collect all issues
        all_issues = []
        all_positive_feedback = []
        
        for review in reviews:
            all_issues.extend(review.get("issues", []))
            all_positive_feedback.extend(review.get("positive_feedback", []))
        
        # Deduplicate issues
        if strategy == "union":
            merged_issues = ResponseParser.deduplicate_issues(all_issues)
        elif strategy == "intersection":
            # Only keep issues that appear in all reviews (by title similarity)
            raise NotImplementedError("Intersection strategy not implemented")
        else:
            merged_issues = all_issues
        
        # Deduplicate positive feedback
        merged_positive_feedback = list(set(all_positive_feedback))
        
        # Create merged summary
        merged_summary = {
            "overall_assessment": f"Merged from {len(reviews)} reviews",
            "security_risks": "",
            "performance_impact": "",
            "maintainability": "",
            "suggested_actions": [],
            "estimated_time_to_fix": 0,
        }
        
        # Calculate metrics
        metrics = ResponseParser.calculate_review_metrics(merged_issues, merged_summary)
        
        merged = {
            "issues": merged_issues,
            "summary": merged_summary,
            "positive_feedback": merged_positive_feedback,
            "metrics": metrics,
            "meta": {
                "merged_from": len(reviews),
                "merge_strategy": strategy,
                "total_input_reviews": len(reviews),
            }
        }
        
        return merged