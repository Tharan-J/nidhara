import httpx

BASE = "http://localhost:8000"


def main():
    with httpx.Client(base_url=BASE, timeout=60.0) as c:
        # 1. Health & Schemes
        r = c.get("/health")
        assert r.status_code == 200, r.text
        schemes = c.get("/schemes").json()
        assert len(schemes) >= 2, f"Expected >=2 schemes, got {len(schemes)}"
        print(f"[OK] Seeded {len(schemes)} schemes")

        # 2. Create Business
        r = c.post(
            "/business",
            json={
                "name": "Lakshmi Tailoring & Embroidery",
                "address": "14 Gandhi Bazaar, Bengaluru",
                "category": "OBC",
                "constitution": "Proprietorship",
                "date_of_establishment": "2024-01-15",
                "pan_number": "ABCDE1234F",
                "sector": "tailoring",
            },
        )
        assert r.status_code == 200, r.text
        user_id = r.json()["user_id"]
        print(f"[OK] Created business user_id={user_id}")

        # 3. Ingest T1 bank entry
        r = c.post(
            "/ingest/text",
            json={
                "user_id": user_id,
                "source_type": "bank_integration",
                "text": "NEFT credit Rs 45,000 from Sri Ganesh Textiles on 10/11/2026 for uniform stitching",
            },
        )
        assert r.status_code == 200, r.text
        print(f"[OK] T1 bank ingest status={r.json()['status']}")

        # 4. Ingest ambiguous T3 entry -> triggers clarification round-trip
        r = c.post(
            "/ingest/text",
            json={
                "user_id": user_id,
                "source_type": "manual_text",
                "text": "Sold bulk festive blouses to local boutique, amount around 25000",
            },
        )
        assert r.status_code == 200, r.text
        ambig = r.json()
        session_id = ambig["session_id"]
        print(f"[OK] Ambiguous ingest status={ambig['status']} session_id={session_id}")

        pending = c.get(f"/clarifications/pending/{user_id}").json()
        if pending:
            ex_id = pending[0]["exchange_id"]
            ans = c.post(
                f"/clarifications/{ex_id}/answer",
                json={
                    "owner_response": "Confirmed exact amount is 25000 and I have the bill photo",
                    "corrected_amount": 25000,
                    "supporting_photo_provided": True,
                },
            )
            assert ans.status_code == 200, ans.text
            print(f"[OK] Clarification answered resolution={ans.json()['resolution']}")

        # 5. Ingest two overdue receivables (Direction A & Direction B)
        c.post(
            "/ingest/text",
            json={
                "user_id": user_id,
                "source_type": "manual_text",
                "text": "Receivable of Rs 15,000 from Ramesh Kumar (individual customer) dated 01/10/2026, still unpaid",
            },
        )
        c.post(
            "/ingest/text",
            json={
                "user_id": user_id,
                "source_type": "invoice_photo",
                "text": "Receivable Invoice #INV-204 of Rs 60,000 from Apex Garments Pvt Ltd dated 15/09/2026, overdue",
            },
        )

        recs = c.get(f"/receivables/{user_id}").json()
        print(f"[OK] Flagged receivables count={len(recs)}: {[r['direction_class'] for r in recs]}")
        for rec in recs:
            if rec["direction_class"] == "A_individual":
                rem = c.post(f"/receivables/{rec['receivable_id']}/send-reminder")
                assert rem.status_code == 200
            elif rec["direction_class"] == "B_institutional":
                sam = c.post(f"/receivables/{rec['receivable_id']}/file-samadhaan")
                assert sam.status_code == 200

        # 6. LSP Query
        lsp = c.post(
            "/lsp/query",
            json={
                "user_id": user_id,
                "stated_purpose": "Need Rs 2,00,000 to buy two industrial sewing machines for expansion",
                "requested_amount": 200000,
                "session_id": session_id,
            },
        )
        assert lsp.status_code == 200, lsp.text
        lsp_data = lsp.json()
        print(f"[OK] LSP purpose={lsp_data['purpose_classification']} prudence={lsp_data['prudence_decision']}")

        # 7. Dossier generation + visualizations
        dos = c.get(
            f"/dossier/{user_id}/PMMY_KISHORE",
            params={"requested_amount": 200000, "session_id": session_id},
        )
        assert dos.status_code == 200, dos.text
        dos_data = dos.json()
        assert "visualizations" in dos_data
        assert len(dos_data["visualizations"]) == 3
        for chart_name, chart_url in dos_data["visualizations"].items():
            img_r = c.get(chart_url)
            assert img_r.status_code == 200, f"Chart {chart_name} not served at {chart_url}"
        print(f"[OK] Dossier generated with 3 visualizations and disclaimer")

        # 8. Admin observability endpoints
        trace = c.get(f"/admin/sessions/{session_id}/trace").json()
        cost = c.get(f"/admin/sessions/{session_id}/cost").json()
        clars = c.get(f"/admin/sessions/{session_id}/clarifications").json()
        graph = c.get(f"/admin/sessions/{session_id}/evidence-graph", params={"user_id": user_id}).json()
        g_cost = c.get("/admin/global/cost-summary").json()
        print(
            f"[OK] Admin observability: trace_events={len(trace)}, session_llm_calls={cost['call_count']}, "
            f"clarifications={len(clars)}, graph_nodes={graph['tier_breakdown']['total_nodes']}, "
            f"global_calls={g_cost['total_llm_calls']}"
        )


if __name__ == "__main__":
    main()
