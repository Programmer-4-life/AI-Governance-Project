# Deploying the dashboard (a link for class)

The dashboard is a Streamlit app. A fresh checkout has no `results/`, so it seeds itself from
`dashboard/demo_data/` (a snapshot of a real run) and opens fully populated. Audits you run from the sidebar
then add to it.

## Option A - Streamlit Community Cloud (free, recommended)
1. Put the project on GitHub (from the project folder):
   ```bash
   git init && git add . && git commit -m "CCARF"
   git branch -M main
   git remote add origin https://github.com/<you>/ccarf.git && git push -u origin main
   ```
   Make the repo **private** if you don't want it public (Community Cloud can deploy private repos).
2. Go to https://share.streamlit.io, sign in with GitHub, **Create app** -> pick the repo.
3. Main file path: `dashboard/app.py`. Advanced settings -> Python **3.11**. Deploy.
4. You get a `https://<name>.streamlit.app` link. Share it; open it once before class so the app is awake
   (free apps sleep after inactivity and take ~30 s to wake).

`requirements.txt` at the repo root is what it installs; the theme comes from `.streamlit/config.toml`.

## Option B - Hugging Face Spaces
New Space -> SDK **Streamlit** -> push the same repo; set `app_file: dashboard/app.py` in the Space README header.

## Option C - run on your laptop and share a temporary link (backup for class)
```bash
streamlit run dashboard/app.py
cloudflared tunnel --url http://localhost:8501     # or: ngrok http 8501
```

## Notes
- The cloud filesystem is ephemeral: audits run on the deployed app are lost when it restarts, then it re-seeds
  from the demo snapshot. That is fine for a demo.
- Anyone with the link can press **Run audit** / **Run planted-fault study** (the study takes ~2 minutes of CPU
  on the free tier). Share the link only with people you trust, or use a private deployment.
- `controls/changelog.yaml` contains the proposer/approver names from the proposal. Remove or change them
  before making the repo public if you don't want names online.
- Everything shown is synthetic data from a simulated system; no real patient data is in the repository.
