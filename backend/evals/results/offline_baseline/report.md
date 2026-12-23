# RAG eval: offline

> **No language model was used.** Embeddings are a hashed bag of words and the
> answer is the retrieved text itself. This run checks parsing, chunking,
> retrieval, refusal and citations; it says nothing about LLM answer quality.

Run `20261223T145543Z_offline` · embeddings `local-hashed-bow` · chat model `none (extractive)` · reranker `lexical`

| Metric | Value |
|---|---|
| Passed | 17/20 |
| Answerable questions passed | 17/17 |
| Unanswerable questions refused | 0/3 |
| Recall@1 / Recall@5 | 1 / 1 |
| MRR | 1 |
| Citation accuracy | 0.709 |
| Answer relevance (proxy) | 0.906 |
| Faithfulness | 1 (trivial: answers are quotes) |
| Query latency p50 / p95 | 6 / 6.6 ms |
| Cost | $0.0000 |

| Question | Category | Result |
|---|---|---|
| q01_msa_payment_term | single_doc | pass |
| q02_pto_accrual_rate | single_doc | pass |
| q03_q3_revenue | single_doc | pass |
| q04_error_code_e01 | single_doc | pass |
| q05_top_customer_q3 | single_doc | pass |
| q06_termination_notice | multi_doc_candidate | pass |
| q07_churn_rate | single_doc | pass |
| q08_widget_service_interval | single_doc | pass |
| q09_liability_cap | single_doc | pass |
| q10_federal_holidays | single_doc | pass |
| q11_company_email_no_answer | no_answer | **fail**: answered, should have refused |
| q12_q4_revenue_no_answer | no_answer | **fail**: answered, should have refused |
| q13_msa_warranty_misattribution | no_answer | **fail**: answered, should have refused |
| q14_confidentiality_paraphrase | paraphrase | pass |
| q15_w1000_power_spec | table_fact | pass |
| q16_security_mfa | single_doc | pass |
| q17_hr_dental_premium | single_doc | pass |
| q18_vendor_payment_terms | single_doc | pass |
| q19_onboarding_benefits_window | single_doc | pass |
| q20_security_incident_sla | single_doc | pass |
