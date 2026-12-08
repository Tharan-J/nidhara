export type EvidenceTier = "T1" | "T2" | "T3" | "T4";

export type VerificationOutcome =
  | "Supported"
  | "Challenged"
  | "Pending"
  | "Manual Review"
  | "Unresolved";

export type GraphNodeType =
  | "Business"
  | "Customer"
  | "Supplier"
  | "Order"
  | "Invoice"
  | "Payment"
  | "BankTransaction"
  | "UPITransaction"
  | "Receipt"
  | "FinancialClaim";

export type RelationshipType =
  | "Placed order"
  | "Generated invoice"
  | "Received payment"
  | "Supports claim"
  | "Same underlying transaction"
  | "Potential duplicate"
  | "Challenged relationship";

export interface EvidenceGraphNodeData {
  id: string;
  label: string;
  nodeType: GraphNodeType;
  amount?: number | null;
  currency?: string;
  date?: string;
  evidenceTier: EvidenceTier;
  verificationOutcome: VerificationOutcome;
  sourceIndependence: "Independent" | "Derived Copy" | "Same Transaction";
  documentRef?: string;
  extractionConfidence?: number;
  duplicateWarning?: string;
  relatedTransactions?: string[];
  calculationRef?: string;
  verificationHistory?: Array<{
    timestamp: string;
    outcome: VerificationOutcome;
    note: string;
  }>;
}

export interface EvidenceGraphEdgeData {
  id: string;
  source: string;
  target: string;
  relationship: RelationshipType;
  established: boolean;
  disputed?: boolean;
  reason?: string;
  sourceEvidenceRef?: string;
}

export interface EvidenceGraphSummary {
  total_evidence_records: number | null;
  supported_receipts: number | null;
  matched_records: number | null;
  unresolved_relationships: number | null;
  potential_duplicates: number | null;
  manual_review_records: number | null;
}

export interface EvidenceGraphPayload {
  business_id: string;
  business_name?: string;
  graph_version: string;
  available_versions?: string[];
  last_updated?: string;
  partial?: boolean;
  summary: EvidenceGraphSummary;
  nodes: EvidenceGraphNodeData[];
  edges: EvidenceGraphEdgeData[];
  innovations?: {
    independent_sources_count?: number;
    duplicate_representations_count?: number;
    documented_expenses?: number;
    estimated_cash_activity?: number;
    calculation_proofs?: Array<{
      id: string;
      metric: string;
      formula: string;
      inputs: string[];
      exclusions: string[];
      version: string;
      result: string;
    }>;
  };
  records?: {
    transactions?: Array<Record<string, unknown>>;
    source_documents?: Array<Record<string, unknown>>;
    verification_history?: Array<Record<string, unknown>>;
    flagged_inconsistencies?: Array<Record<string, unknown>>;
    calculation_history?: Array<Record<string, unknown>>;
    version_comparison?: Array<Record<string, unknown>>;
  };
}
