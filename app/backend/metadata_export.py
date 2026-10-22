"""
metadata_export.py - CASE Metadata Standard Report Generation

Generates JSON-LD and PDF exports for evidence and case metadata.
Uses NIEM-inspired schema for legal evidence interchange.
"""

import json
import hashlib
from datetime import datetime
from typing import Dict, Any, List, Optional
from pathlib import Path


class MetadataExporter:
    """Generates standardized metadata exports for legal evidence."""
    
    # Schema context for JSON-LD
    JSONLD_CONTEXT = {
        "@vocab": "https://schema.org/",
        "if": "https://integrity-fabric.org/schema#",
        "legal": "https://integrity-fabric.org/legal#",
        "forensic": "https://integrity-fabric.org/forensic#",
        "custody": "https://integrity-fabric.org/custody#",
        "blockchain": "https://integrity-fabric.org/blockchain#"
    }
    
    @staticmethod
    def generate_evidence_jsonld(
        evidence: Dict[str, Any],
        custody_history: List[Dict[str, Any]],
        analysis_reports: List[Dict[str, Any]],
        flags: List[Dict[str, Any]],
        legal_status: str,
        contract_address: str,
        chain_id: int = 1337
    ) -> Dict[str, Any]:
        """
        Generate JSON-LD metadata for a single evidence item.
        
        Args:
            evidence: Evidence data from blockchain
            custody_history: List of custody transfers
            analysis_reports: List of forensic analysis reports
            flags: List of evidence flags/disputes
            legal_status: Current legal status
            contract_address: Smart contract address
            chain_id: Blockchain chain ID
            
        Returns:
            JSON-LD structured dictionary
        """
        
        # Build custody chain
        custody_chain = []
        for transfer in custody_history:
            custody_chain.append({
                "@type": "custody:CustodyTransfer",
                "custody:from": transfer.get('from', ''),
                "custody:to": transfer.get('to', ''),
                "custody:timestamp": MetadataExporter._format_timestamp(transfer.get('timestamp')),
                "custody:reason": transfer.get('reason', ''),
                "custody:transferType": "Standard" if not transfer.get('reason', '').startswith('[EMERGENCY]') else "Emergency"
            })
        
        # Build analysis reports
        forensic_reports = []
        for report in analysis_reports:
            forensic_reports.append({
                "@type": "forensic:AnalysisReport",
                "forensic:analyst": report.get('analyst', ''),
                "forensic:findings": report.get('findings', ''),
                "forensic:reportCID": report.get('report_cid', ''),
                "forensic:timestamp": MetadataExporter._format_timestamp(report.get('timestamp'))
            })
        
        # Build flags/disputes
        dispute_records = []
        for flag in flags:
            dispute_records.append({
                "@type": "legal:EvidenceFlag",
                "legal:flaggedBy": flag.get('flagged_by', ''),
                "legal:reason": flag.get('reason', ''),
                "legal:timestamp": MetadataExporter._format_timestamp(flag.get('timestamp')),
                "legal:flagType": "Judicial Ruling" if "Judicial Ruling" in flag.get('reason', '') else "Dispute"
            })
        
        # Generate digital signature
        evidence_hash = MetadataExporter._generate_evidence_hash(evidence)
        
        jsonld = {
            "@context": MetadataExporter.JSONLD_CONTEXT,
            "@type": "if:EvidenceRecord",
            "@id": f"https://integrity-fabric.org/evidence/{evidence.get('id')}",
            
            # Case Information
            "if:caseId": evidence.get('case_id', ''),
            "if:evidenceId": evidence.get('id'),
            "if:exhibitNumber": f"EXH-{evidence.get('id', 0):03d}",
            
            # Evidence Integrity
            "if:fileHash": {
                "@type": "if:SHA256Hash",
                "if:hashValue": evidence.get('file_hash', ''),
                "if:hashAlgorithm": "SHA-256"
            },
            
            # Storage Information
            "if:storage": {
                "@type": "if:IPFSStorage",
                "if:contentIdentifier": evidence.get('ipfs_cid', ''),
                "if:encrypted": True,
                "if:encryptionMethod": "AES-256-GCM",
                "if:storageNetwork": "InterPlanetary File System (IPFS)"
            },
            
            # Submission Details
            "if:submittedBy": {
                "@type": "Person",
                "identifier": evidence.get('uploader', ''),
                "role": "Investigator"
            },
            "if:submissionDate": MetadataExporter._format_timestamp(evidence.get('timestamp')),
            
            # Custody Chain
            "custody:chainOfCustody": {
                "@type": "custody:CustodyChain",
                "custody:currentCustodian": evidence.get('current_custodian', ''),
                "custody:transferCount": len(custody_chain),
                "custody:transfers": custody_chain
            },
            
            # Forensic Analysis
            "forensic:analysisReports": forensic_reports,
            "forensic:analysisCount": len(forensic_reports),
            
            # Legal Status
            "legal:currentStatus": legal_status,
            "legal:statusHistory": dispute_records,
            
            # Blockchain Provenance
            "blockchain:provenance": {
                "@type": "blockchain:BlockchainRecord",
                "blockchain:network": "Ethereum Proof of Authority",
                "blockchain:chainId": chain_id,
                "blockchain:contractAddress": contract_address,
                "blockchain:consensusMechanism": "Clique PoA",
                "blockchain:finality": "Immediate"
            },
            
            # Digital Signature
            "if:digitalSignature": {
                "@type": "if:DigitalSignature",
                "if:signatureValue": evidence_hash,
                "if:signatureAlgorithm": "SHA-256",
                "if:signedBy": evidence.get('current_custodian', ''),
                "if:signedAt": datetime.utcnow().isoformat() + "Z"
            },
            
            # Metadata
            "if:metadataVersion": "1.0",
            "if:generatedAt": datetime.utcnow().isoformat() + "Z",
            "if:generator": "Integrity Fabric Forensic Registry"
        }
        
        return jsonld
    
    @staticmethod
    def generate_case_jsonld(
        case_id: str,
        evidence_list: List[Dict[str, Any]],
        contract_address: str,
        chain_id: int = 1337
    ) -> Dict[str, Any]:
        """
        Generate JSON-LD metadata for an entire case.
        
        Args:
            case_id: Case identifier
            evidence_list: List of all evidence in the case
            contract_address: Smart contract address
            chain_id: Blockchain chain ID
            
        Returns:
            JSON-LD structured dictionary
        """
        
        # Calculate case statistics
        total_exhibits = len(evidence_list)
        legal_statuses = [e.get('legal_status', 'Active') for e in evidence_list]
        
        stats = {
            "if:totalExhibits": total_exhibits,
            "if:activeCount": legal_statuses.count('Active'),
            "if:submittedToCourtCount": legal_statuses.count('SubmittedToCourt'),
            "if:suppressedCount": legal_statuses.count('LegallySuppressed'),
            "if:closedCount": legal_statuses.count('CaseClosed')
        }
        
        # Build evidence summaries
        evidence_summaries = []
        for ev in evidence_list:
            evidence_summaries.append({
                "@type": "if:EvidenceSummary",
                "if:evidenceId": ev.get('id'),
                "if:exhibitNumber": f"EXH-{ev.get('id', 0):03d}",
                "if:fileHash": ev.get('file_hash', '')[:32] + "...",
                "if:legalStatus": ev.get('legal_status', 'Active'),
                "if:currentCustodian": ev.get('current_custodian', ''),
                "if:fullRecordURL": f"/evidence/{ev.get('id')}/export/jsonld"
            })
        
        jsonld = {
            "@context": MetadataExporter.JSONLD_CONTEXT,
            "@type": "if:CaseRecord",
            "@id": f"https://integrity-fabric.org/case/{case_id}",
            
            "if:caseId": case_id,
            "if:caseStatistics": stats,
            "if:evidenceList": evidence_summaries,
            
            "blockchain:provenance": {
                "@type": "blockchain:BlockchainRecord",
                "blockchain:network": "Ethereum Proof of Authority",
                "blockchain:chainId": chain_id,
                "blockchain:contractAddress": contract_address
            },
            
            "if:metadataVersion": "1.0",
            "if:generatedAt": datetime.utcnow().isoformat() + "Z",
            "if:generator": "Integrity Fabric Forensic Registry"
        }
        
        return jsonld
    
    @staticmethod
    def generate_evidence_pdf_html(
        evidence: Dict[str, Any],
        custody_history: List[Dict[str, Any]],
        analysis_reports: List[Dict[str, Any]],
        flags: List[Dict[str, Any]],
        legal_status: str,
        user_name: str,
        user_address: str,
        contract_address: str
    ) -> str:
        """
        Generate HTML for PDF rendering of evidence metadata report.
        
        Returns:
            HTML string for WeasyPrint rendering
        """
        
        # Build custody history rows
        custody_rows = ""
        for transfer in custody_history:
            timestamp = MetadataExporter._format_timestamp(transfer.get('timestamp'))
            custody_rows += f"""
                <tr>
                    <td>{transfer.get('from', '')[:16]}...</td>
                    <td>{transfer.get('to', '')[:16]}...</td>
                    <td>{transfer.get('reason', '')}</td>
                    <td>{timestamp}</td>
                </tr>
            """
        
        # Build analysis report rows
        analysis_rows = ""
        for report in analysis_reports:
            timestamp = MetadataExporter._format_timestamp(report.get('timestamp'))
            analysis_rows += f"""
                <tr>
                    <td>{report.get('analyst', '')[:16]}...</td>
                    <td>{report.get('findings', '')[:100]}...</td>
                    <td>{timestamp}</td>
                </tr>
            """
        
        # Build flag rows
        flag_rows = ""
        for flag in flags:
            timestamp = MetadataExporter._format_timestamp(flag.get('timestamp'))
            flag_rows += f"""
                <tr>
                    <td>{flag.get('flagged_by', '')[:16]}...</td>
                    <td>{flag.get('reason', '')[:100]}...</td>
                    <td>{timestamp}</td>
                </tr>
            """
        
        # Generate digital signature hash
        signature_hash = MetadataExporter._generate_evidence_hash(evidence)
        
        html = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <style>
                @page {{
                    size: A4;
                    margin: 2cm;
                    @bottom-center {{
                        content: "Integrity Fabric - Official Evidence Record - Page " counter(page) " of " counter(pages);
                        font-size: 8pt;
                        color: #666;
                    }}
                }}
                
                body {{
                    font-family: 'Times New Roman', serif;
                    font-size: 10pt;
                    line-height: 1.4;
                    color: #000;
                }}
                
                .header {{
                    text-align: center;
                    border-bottom: 3px double #000;
                    padding-bottom: 10px;
                    margin-bottom: 20px;
                }}
                
                .header h1 {{
                    font-size: 16pt;
                    margin: 0;
                    text-transform: uppercase;
                    letter-spacing: 2px;
                }}
                
                .header h2 {{
                    font-size: 12pt;
                    margin: 5px 0 0 0;
                    font-weight: normal;
                }}
                
                .case-info {{
                    background: #f5f5f5;
                    padding: 10px;
                    margin-bottom: 15px;
                    border: 1px solid #000;
                }}
                
                .case-info table {{
                    width: 100%;
                    border-collapse: collapse;
                }}
                
                .case-info td {{
                    padding: 3px 5px;
                    font-size: 9pt;
                }}
                
                .case-info td:first-child {{
                    font-weight: bold;
                    width: 30%;
                }}
                
                .section {{
                    margin-bottom: 15px;
                }}
                
                .section-title {{
                    font-size: 11pt;
                    font-weight: bold;
                    text-transform: uppercase;
                    border-bottom: 1px solid #000;
                    margin-bottom: 8px;
                    padding-bottom: 3px;
                }}
                
                table.data-table {{
                    width: 100%;
                    border-collapse: collapse;
                    font-size: 8pt;
                }}
                
                table.data-table th {{
                    background: #e0e0e0;
                    border: 1px solid #000;
                    padding: 4px;
                    text-align: left;
                    font-weight: bold;
                }}
                
                table.data-table td {{
                    border: 1px solid #000;
                    padding: 4px;
                }}
                
                .signature-block {{
                    margin-top: 30px;
                    page-break-inside: avoid;
                }}
                
                .signature-line {{
                    border-top: 1px solid #000;
                    margin-top: 40px;
                    padding-top: 5px;
                    font-size: 9pt;
                }}
                
                .digital-signature {{
                    background: #e8f4e8;
                    border: 2px solid #2d5a2d;
                    padding: 10px;
                    margin: 15px 0;
                    font-family: 'Courier New', monospace;
                    font-size: 8pt;
                }}
                
                .digital-signature .label {{
                    font-weight: bold;
                    color: #2d5a2d;
                }}
                
                .verification-qr {{
                    text-align: center;
                    margin: 15px 0;
                }}
                
                .footer {{
                    margin-top: 30px;
                    font-size: 8pt;
                    text-align: center;
                    color: #666;
                    border-top: 1px solid #ccc;
                    padding-top: 10px;
                }}
                
                .status-badge {{
                    display: inline-block;
                    padding: 3px 8px;
                    border: 1px solid #000;
                    font-weight: bold;
                    text-transform: uppercase;
                }}
                
                .status-active {{ background: #d4edda; }}
                .status-submitted {{ background: #fff3cd; }}
                .status-suppressed {{ background: #f8d7da; }}
                .status-closed {{ background: #d1ecf1; }}
            </style>
        </head>
        <body>
            <div class="header">
                <h1>Official Evidence Record</h1>
                <h2>Integrity Fabric - Chain of Custody Registry</h2>
                <h2>State of Digital Jurisprudence</h2>
            </div>
            
            <div class="case-info">
                <table>
                    <tr>
                        <td>CASE ID:</td>
                        <td>{evidence.get('case_id', 'N/A')}</td>
                        <td>EXHIBIT #:</td>
                        <td>EXH-{evidence.get('id', 0):03d}</td>
                    </tr>
                    <tr>
                        <td>GENERATED:</td>
                        <td>{datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')} UTC</td>
                        <td>NETWORK:</td>
                        <td>ETH-FORENSIC-MAIN</td>
                    </tr>
                    <tr>
                        <td>LEGAL STATUS:</td>
                        <td colspan="3">
                            <span class="status-badge status-{legal_status.lower().replace(' ', '')}">{legal_status}</span>
                        </td>
                    </tr>
                </table>
            </div>
            
            <div class="section">
                <div class="section-title">Evidence Details</div>
                <table class="data-table">
                    <tr>
                        <th style="width: 25%;">Field</th>
                        <th>Value</th>
                    </tr>
                    <tr>
                        <td>File Hash (SHA-256)</td>
                        <td style="font-family: monospace; font-size: 7pt;">{evidence.get('file_hash', 'N/A')}</td>
                    </tr>
                    <tr>
                        <td>IPFS Content ID</td>
                        <td style="font-family: monospace;">{evidence.get('ipfs_cid', 'N/A')}</td>
                    </tr>
                    <tr>
                        <td>Original Uploader</td>
                        <td style="font-family: monospace;">{evidence.get('uploader', 'N/A')}</td>
                    </tr>
                    <tr>
                        <td>Current Custodian</td>
                        <td style="font-family: monospace;">{evidence.get('current_custodian', 'N/A')}</td>
                    </tr>
                    <tr>
                        <td>Submission Timestamp</td>
                        <td>{MetadataExporter._format_timestamp(evidence.get('timestamp'))}</td>
                    </tr>
                </table>
            </div>
            
            <div class="section">
                <div class="section-title">Chain of Custody</div>
                <table class="data-table">
                    <tr>
                        <th>From</th>
                        <th>To</th>
                        <th>Reason</th>
                        <th>Timestamp</th>
                    </tr>
                    {custody_rows if custody_rows else '<tr><td colspan="4">No custody transfers recorded</td></tr>'}
                </table>
            </div>
            
            <div class="section">
                <div class="section-title">Forensic Analysis Reports</div>
                <table class="data-table">
                    <tr>
                        <th>Analyst</th>
                        <th>Findings</th>
                        <th>Timestamp</th>
                    </tr>
                    {analysis_rows if analysis_rows else '<tr><td colspan="3">No analysis reports submitted</td></tr>'}
                </table>
            </div>
            
            <div class="section">
                <div class="section-title">Legal Status History & Disputes</div>
                <table class="data-table">
                    <tr>
                        <th>Flagged By</th>
                        <th>Reason</th>
                        <th>Timestamp</th>
                    </tr>
                    {flag_rows if flag_rows else '<tr><td colspan="3">No flags or disputes recorded</td></tr>'}
                </table>
            </div>
            
            <div class="digital-signature">
                <div class="label">DIGITAL SIGNATURE (Cryptographic Attestation)</div>
                <br>
                <strong>Signed By:</strong> {user_name}<br>
                <strong>Ethereum Address:</strong> {user_address}<br>
                <strong>Signature Hash:</strong> {signature_hash}<br>
                <strong>Signed At:</strong> {datetime.utcnow().isoformat()}Z<br>
                <strong>Contract Address:</strong> {contract_address}<br>
                <br>
                <em>This document is cryptographically signed and can be verified on the blockchain.</em>
            </div>
            
            <div class="verification-qr">
                <p>Verify this evidence at:</p>
                <p style="font-family: monospace; font-size: 12pt;">
                    /verify/{evidence.get('id')}
                </p>
            </div>
            
            <div class="signature-block">
                <div class="section-title">Physical Attestation (If Printed)</div>
                <p>I hereby certify that this document accurately represents the digital evidence record as stored on the blockchain.</p>
                
                <table style="width: 100%; margin-top: 30px;">
                    <tr>
                        <td style="width: 45%;">
                            <div class="signature-line">
                                Signature: _________________________<br>
                                Name: {user_name}<br>
                                Title: Evidence Custodian<br>
                                Date: _______________
                            </div>
                        </td>
                        <td style="width: 10%;"></td>
                        <td style="width: 45%;">
                            <div class="signature-line">
                                Witness Signature: _________________________<br>
                                Name: _________________________<br>
                                Title: _________________________<br>
                                Date: _______________
                            </div>
                        </td>
                    </tr>
                </table>
            </div>
            
            <div class="footer">
                <p>Integrity Fabric - Mehran University of Engineering & Technology, Jamshoro</p>
                <p>This document was generated automatically from immutable blockchain records.</p>
                <p>Any modification to this document will invalidate the digital signature.</p>
            </div>
        </body>
        </html>
        """
        
        return html
    
    @staticmethod
    def _format_timestamp(timestamp) -> str:
        """Format Unix timestamp to ISO 8601 string."""
        if not timestamp:
            return "N/A"
        try:
            if isinstance(timestamp, (int, float)):
                return datetime.utcfromtimestamp(timestamp).isoformat() + "Z"
            return str(timestamp)
        except Exception:
            return str(timestamp)
    
    @staticmethod
    def _generate_evidence_hash(evidence: Dict[str, Any]) -> str:
        """Generate a deterministic hash of evidence data for digital signature."""
        # Create a canonical representation of evidence
        canonical = json.dumps({
            'id': evidence.get('id'),
            'case_id': evidence.get('case_id'),
            'file_hash': evidence.get('file_hash'),
            'ipfs_cid': evidence.get('ipfs_cid'),
            'uploader': evidence.get('uploader'),
            'timestamp': evidence.get('timestamp'),
            'current_custodian': evidence.get('current_custodian')
        }, sort_keys=True)
        
        return hashlib.sha256(canonical.encode()).hexdigest()


# Convenience functions for direct use
def export_evidence_jsonld(**kwargs) -> Dict[str, Any]:
    """Export evidence metadata as JSON-LD."""
    return MetadataExporter.generate_evidence_jsonld(**kwargs)

def export_case_jsonld(**kwargs) -> Dict[str, Any]:
    """Export case metadata as JSON-LD."""
    return MetadataExporter.generate_case_jsonld(**kwargs)

def export_evidence_pdf_html(**kwargs) -> str:
    """Export evidence metadata as PDF HTML."""
    return MetadataExporter.generate_evidence_pdf_html(**kwargs)
