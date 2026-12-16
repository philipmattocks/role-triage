# Setting Up Role Triage (`chem`) on a MacBook

A step-by-step guide for doing a one-time setup on your wife's MacBook so Role Triage runs automatically in the background and opens like a normal desktop app—no Terminal needed for her day-to-day.

---

## Before You Start (on Your Mac)

1. **Push the latest code to GitHub** (if you haven't already):
   ```bash
   git push
   ```
   *(If the repo is private on GitHub, make sure you have your GitHub login/PAT ready, or AirDrop the `role-triage` folder directly instead of cloning.)*
2. **Create a dedicated OpenRouter API key** at <https://openrouter.ai/keys> with its own monthly spend cap.
3. Have a copy of her **CV** (Markdown or plain text) handy so you can paste it into Settings at the end.

---

## Step 1: Open Terminal on Her MacBook

Press `Cmd + Space`, type **Terminal**, and press **Return**.

---

## Step 2: Install Homebrew (and `git`)

Run:

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

- Enter her **Mac login password** when prompted (characters won't appear as you type) and press **Return**.
- If Xcode Command Line Tools are not installed yet, Homebrew will install them automatically (this also installs `git`).
- **Important (Apple Silicon M1/M2/M3/M4 Macs):** At the end of the installer output, look for the **"Next steps:"** section and run the two commands it prints to add `brew` to her `PATH`. They look like this (replace `<username>` with her Mac username, or just copy the exact lines Homebrew prints):
  ```bash
  echo >> ~/.zprofile
  echo 'eval "$(/opt/homebrew/bin/brew shellenv)"' >> ~/.zprofile
  eval "$(/opt/homebrew/bin/brew shellenv)"
  ```

Verify Homebrew works:
```bash
brew --version
```

---

## Step 3: Install `uv` and `node`

`uv` manages Python and backend packages automatically; `node` (`npm`) builds the web UI.

```bash
brew install uv node
```

---

## Step 4: Download Role Triage into `~/.role-triage`

Putting it in `~/.role-triage` keeps it **hidden in Finder** (so she won't accidentally move or delete it), **outside iCloud Drive**, and **away from macOS Desktop/Documents permission prompts**.

```bash
git clone https://github.com/philipmattocks/role-triage.git ~/.role-triage
cd ~/.role-triage
```

*(If you AirDropped the folder instead of using `git clone`, move it to `~/.role-triage` and `cd ~/.role-triage`.)*

---

## Step 5: Configure `.env`

Create `.env` from the template and open it to add her OpenRouter key:

```bash
cp .env.example .env
nano .env
```

Make sure `.env` contains (uncomment `ROLE_TRIAGE_PROFILE=chem` and replace the API key):

```env
OPENROUTER_API_KEY=sk-or-v1-PASTE-HER-KEY-HERE
ROLE_TRIAGE_PROFILE=chem
```

To save in `nano`: press **`Ctrl + O`**, press **Return**, then press **`Ctrl + X`**.

---

## Step 6: Install & Start the Background Service

Run the installer script for the `chem` profile on port `8000`:

```bash
./scripts/install-macos-service.sh chem 8000
```

This will:
- Install Python 3.12+ and backend dependencies via `uv sync`
- Build the frontend bundle (`frontend/dist`)
- Install a macOS `LaunchAgent` at `~/Library/LaunchAgents/com.role-triage.chem.plist`
- Start Role Triage immediately at **`http://127.0.0.1:8000`** and auto-start it whenever she logs into her MacBook

Verify it's running by opening <http://127.0.0.1:8000> in a browser.

---

## Step 7: Make It 1-Click for Her (No Terminal Needed)

### Option A — Chrome (clean standalone app window)
1. Open **`http://127.0.0.1:8000`** in Chrome.
2. Click the **`⋮`** menu (top right) → **Cast, save, and share** → **Install page as app…**
3. Name it **Role Triage** and click **Install**.
4. Right-click its Dock icon → **Options** → **Keep in Dock**.

### Option B — Safari (macOS Sonoma or newer)
1. Open **`http://127.0.0.1:8000`** in Safari.
2. In the menu bar click **File** → **Add to Dock…**
3. Name it **Role Triage** and click **Add**.

*(On older macOS with Safari, just bookmark `http://127.0.0.1:8000` to her Favorites Bar or drag the URL to her Desktop.)*

---

## Step 8: Configure Her CV & Preferences in the App

1. Open **Role Triage** and click the **Settings (gear icon)** in the sidebar.
2. **CV tab:** Paste her full CV in Markdown (or plain text).
3. **Preferences tab:** Fill in her current/target salary and adjust commute or dealbreaker notes if needed.
4. **Project Notes tab:** Add short write-ups of key R&D projects (polymer/bio-leather, silicone adhesives, patents, scale-up wins) so the triage analyst, CV writer, and interview coach can reference concrete evidence.
5. Click **Save Settings**.

Her data is stored locally on her MacBook at `~/.role-triage/data/chem/triage.db`.

---

## Updating Later

Whenever you push new updates to GitHub, run this in Terminal on her MacBook:

```bash
cd ~/.role-triage && ./scripts/update-macos-service.sh chem
```

This pulls the latest code, syncs dependencies, rebuilds the frontend, and restarts the background service.

---

## Troubleshooting

- **Check if the service is running:**
  ```bash
  launchctl list | grep role-triage
  ```
- **View logs (if the page won't load):**
  ```bash
  tail -n 50 ~/Library/Logs/RoleTriage/chem.err.log
  tail -n 50 ~/Library/Logs/RoleTriage/chem.out.log
  ```
- **Restart the service:**
  ```bash
  launchctl unload ~/Library/LaunchAgents/com.role-triage.chem.plist
  launchctl load -w ~/Library/LaunchAgents/com.role-triage.chem.plist
  ```
- **Stop / uninstall the service:**
  ```bash
  launchctl unload ~/Library/LaunchAgents/com.role-triage.chem.plist
  rm ~/Library/LaunchAgents/com.role-triage.chem.plist
  ```
