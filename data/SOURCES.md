# Data provenance / источники

Included `knowledge.json` and `evaluation.jsonl` are original synthetic demo data for a fictional store, not Sulpak or real customer messages. They are not training data or independent validation.

External candidate sources (not bundled; inspect dataset cards and terms before use):
- https://huggingface.co/datasets/tasksource/help-desk-tickets — historical IT support, not necessarily retail or label-compatible. Original https://data.mendeley.com/datasets/btm76zndnt/3 .
- https://huggingface.co/datasets/bitext/Bitext-customer-support-llm-chatbot-training-dataset — synthetic intents; inspect CDLA Sharing terms.
- https://huggingface.co/datasets/mangi-llm/kazakh-customer-support-qa — curated Kazakh QA.
- https://huggingface.co/datasets/A11Sunday/support-json-ru — synthetic Russian cases.
- https://www.sulpak.kz/Article/225/dostavka_i_oplata and https://www.sulpak.kz/Article/200/garantiya_i_vozvrat — public candidate knowledge sources, not permission to impersonate/copy or claim partnership. Obtain permission before use; paste authorized extracts into KB.

No real customer PII is included. The download script requires internet; this preparation environment could not resolve Hugging Face. Inspect/anonymize real records locally before using them; never import old tickets into a company's factual knowledge base.
