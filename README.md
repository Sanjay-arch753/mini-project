# Real Estate Listing Assistant

## Problem and Dataset Source
<!-- Agents upload listings, buyers search in one sentence. Dataset: synthetic, made by generate_data.py. -->

## AI Workflow and Prompts
<!-- Explain the 3 AI features (filters, description, comparison) and what is done in pandas vs AI. See prompts/prompts.md. -->

## Model Used
openai/gpt-oss-20b via Groq API

## Test Results
<!-- Summarise test-log.md: how many passed/failed, notable failures. -->

## Improvement and Re-test
<!-- The ONE prompt change (v2), why, and the re-test result. -->

## Responsible AI Checks
<!-- Pandas-only numbers, fact check on descriptions, banned words, direction check, no listing rows sent for filtering, synthetic data only. -->

## Live App Link
<!-- Streamlit Community Cloud URL. API key stored in app Secrets (GROQ_API_KEY). -->

## Run locally
1. `pip install -r requirements.txt`
2. `python generate_data.py`
3. Create `.streamlit/secrets.toml` with `GROQ_API_KEY = "your_key"` (see `.streamlit/secrets.toml.example`)
4. `streamlit run app.py`, then tick "Use sample data"
