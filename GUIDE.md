# Probashi Docs: beginner's guide for Ubuntu

This guide takes you from "I have a zip file" to "the app is running in my browser". You do not need to understand the code to run it.

Copy each command into the Terminal (open it with **Ctrl + Alt + T**) and press Enter. Lines that start with `#` are comments, so you can skip them.

---

## 1. What this project is

**Probashi Docs** helps an agency that sends workers abroad (to Saudi Arabia, Malaysia and so on). Every worker needs seven documents: passport, police clearance, medical report, training certificate, BMET card, visa and flight ticket. If a medical report expires before the visa is stamped, the agency loses money.

The app does three things:

1. **Keeps a list of workers and their documents**, and shows what is expired, expiring soon, missing or rejected.
2. **Shows an overview**: how many workers are at each step, and which documents need attention.
3. **Has an assistant you can chat with**, for example "Which documents expire in the next 30 days?". It answers from your real data.

### The pieces

```
  Your browser
       |
       v
  [ Backend ]  ----->  [ Database ]            stores workers, documents, users
   (the app)   ----->  [ Embedding service ]   turns text into numbers, so the assistant can search notes
               ----->  [ AI provider ]         free service on the internet (Groq) that writes the chat answers
```

**Docker** is a tool that runs all these pieces for you with one command. That is why you install Docker first.

---

## 2. Install Docker (one time)

These are the official steps from Docker's website, for Ubuntu 22.04, 24.04 and 26.04.

```bash
# 1. Remove old or conflicting versions (it is fine if it says nothing is installed)
sudo apt remove $(dpkg --get-selections docker.io docker-compose docker-compose-v2 docker-doc docker-buildx podman-docker containerd runc | cut -f1)

# 2. Add Docker's package source
sudo apt update
sudo apt install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc

sudo tee /etc/apt/sources.list.d/docker.sources <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF

sudo apt update

# 3. Install Docker
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

# 4. Test it
sudo docker run hello-world
```

You should see a message that starts with "Hello from Docker!".

**Use Docker without typing `sudo` every time:**

```bash
sudo usermod -aG docker $USER
newgrp docker
docker run hello-world      # should work now without sudo
```

If it still says "permission denied", log out of Ubuntu and log in again.

---

## 3. Get a free AI key (2 minutes)

Only the chat assistant needs this. Everything else works without it, so you can skip this step and add it later.

1. Go to <https://console.groq.com> and sign up (it is free).
2. Open **API Keys** and click **Create API Key**.
3. Copy the key. It starts with `gsk_`. Keep it private, like a password.

---

## 4. Set up the project

```bash
sudo apt install -y unzip
cd ~
unzip ~/Downloads/probashi-docs.zip      # change the path if the zip is somewhere else
cd ~/probashi-docs
cp .env.example .env
```

The file `.env` holds your settings. Fill in the two things it needs:

```bash
# A secret used to sign logins (this creates a random one for you)
sed -i "s|^JWT_SECRET_KEY=.*|JWT_SECRET_KEY=$(openssl rand -hex 32)|" .env

# Your Groq key (paste it when asked, then press Enter)
read -r -p "Paste your Groq key: " KEY && sed -i "s|^LLM_API_KEY=.*|LLM_API_KEY=$KEY|" .env
```

If you skipped the AI key, skip the second command.

To check or edit the file by hand, run `nano .env`. Save with **Ctrl + O**, Enter, and exit with **Ctrl + X**.

---

## 5. Start the app

```bash
docker compose up --build
```

**The first start takes a while** (from a few minutes to 20 minutes, depending on your internet). Docker downloads the database, the embedding service and its language model, and then builds the app. The next starts take seconds.

The app is ready when you see lines like these in the Terminal:

```
backend-1  | Running migrations...
backend-1  | Seeding demo data...
backend-1  | Uvicorn running on http://0.0.0.0:8000
```

A few minutes later you will also see `ingested ... chunks` lines. That is the assistant's notes being loaded. The assistant can answer questions about those notes only after that.

Now open your browser at **<http://localhost:8000/app/>**.

Sign in with the demo accounts:

| Account | Email | Password | What it can do |
| --- | --- | --- | --- |
| Agency owner | `admin@example.com` | `admin12345` | everything |
| Office staff | `staff@example.com` | `staff12345` | look at everything and update documents, but not add or delete workers |

All the people in the demo data are made up.

---

## 6. A quick tour (10 minutes)

1. **Overview.** The row of boxes shows how many workers are at each step. Under it, "Needs attention" lists expired or expiring documents. Click a worker's name.
2. **Worker page.** Each document has a stamp: *Valid*, *Expiring*, *Expired*, *Missing*, *To verify* or *Rejected*. Change a status or expiry date and press **Save**. The stamp and the "Next step" message update.
3. **Workers.** Search by name, passport or phone, and filter by country or stage. As the owner, try **Add worker**. Adding the same passport number twice is refused, which is intended.
4. **Assistant.** Click a suggested question, or try:
   - "Which documents expire in the next 30 days?"
   - "What is missing for Rahim Uddin?"
   - "How many workers are at the visa stage?"
   - "In what order should a worker's documents be collected?"
5. **Sign in as staff** (sign out first) and notice that the **Add worker** button is gone.
6. **API pages.** Open <http://localhost:8000/docs> to see every API request the app can make. Click **Authorize** and log in to try them.

---

## 7. Everyday commands

Run these inside the `probashi-docs` folder.

| I want to... | Command |
| --- | --- |
| Stop the app | press **Ctrl + C** in the Terminal where it is running |
| Start it again | `docker compose up` |
| Run it in the background | `docker compose up -d` |
| See what it is doing | `docker compose logs -f backend` (stop watching with Ctrl + C) |
| Stop and remove the containers (your data stays) | `docker compose down` |
| **Delete all data and start fresh** | `docker compose down -v` |
| After I changed the code | `docker compose up --build` |

---

## 8. If something goes wrong

Look for your message below. If it is not here, run `docker compose logs --tail 60` and send me the output (remove any key or password first).

| What you see | What it means and what to do |
| --- | --- |
| `permission denied ... /var/run/docker.sock` | Run the `usermod` and `newgrp` commands in step 2, or log out and in again. |
| `docker: 'compose' is not a command` | The Docker Compose plugin is missing. Repeat step 2, which installs `docker-compose-plugin`. |
| `required variable JWT_SECRET_KEY is missing` or `Set JWT_SECRET_KEY in .env` | Run the first `sed` command in step 4, then try again. |
| `port is already allocated` (for 8000 or 8080) | Another program uses that port. Find it with `sudo ss -ltnp \| grep 8000` and stop it. |
| The chat says `missing LLM_API_KEY` | You skipped the AI key. Do step 3, then run `docker compose up -d --force-recreate backend`. |
| The chat says `free AI quota is used up` | The free plan's limit was reached. Wait a minute and try again. |
| Assistant or search says `embedding service is unavailable` | It is still downloading its model. Watch it with `docker compose logs -f embeddings`. When it is ready, run `docker compose exec backend python -m scripts.ingest`. |
| A question about the notes says nothing was found | The notes may still be loading. Look for `ingested ... chunks` lines in `docker compose logs backend`. |
| `no space left on device` | Free some disk space, or run `docker system prune` (it deletes unused Docker data). |
| The page does not load at all | Check that `docker compose ps` shows the `backend` container as running. Then check the logs. |

**Please note:** I could not run Docker myself while building this, so your first start is the first real test. If a step fails, the message you see is exactly what I need to fix it.

---

## 9. Where things are in the code

You can ignore this until you are curious. The code is organized by feature.

```
app/
  main.py              starts the app and connects the pieces
  core/                settings, database connection, login security, error messages
  modules/             one folder per feature:
    auth/                register, login, "who am I", roles (owner and staff)
    workers/             the worker list: add, edit, delete, search, filters
    documents/           the seven documents per worker, expiry dates, checklist
    dashboard/           the numbers on the overview page
    knowledge/           the assistant's notes and how it searches them
    chat/                the chat endpoint and the assistant's instructions
  agent/tools.py       the things the assistant is allowed to look up in the database
  integrations/        talking to outside services (AI provider, embedding service)
  mcp_server/          lets other AI apps use the same tools (optional)
alembic/               database changes, recorded step by step
scripts/               seed.py (demo data) and ingest.py (load the assistant's notes)
data/knowledge/        the notes the assistant can search (plain text files you can edit)
frontend/index.html    the web page you see in the browser
tests/                 automatic checks of the code
```

Inside each feature folder, files have a fixed job:

- `controllers.py` receives the web request.
- `services.py` holds the rules ("a passport number must be unique").
- `repositories.py` talks to the database.
- `schemas.py` describes the shape of data going in and out.
- `models.py` describes the database tables.

**To change the assistant's notes:** edit or add `.md` files in `data/knowledge/`, then run `docker compose exec backend python -m scripts.ingest`. (After adding files, run `docker compose up --build` first so the container includes them.)

**To change what the assistant says or how it behaves:** edit `app/modules/chat/prompts.py`.

---

## 10. Next steps

- **Use a hosted database (Supabase) instead of the one in Docker:** see "Use Supabase for the database" in `README.md`. You then start the app with `docker compose -f docker-compose.supabase.yml up --build`.
- **Put it on the internet for free:** read `DEPLOY.md`.
- **Other free AI providers** (Gemini, OpenRouter, Ollama): see "Free AI setup" in `README.md`.
- **Before using real worker data:** change the demo passwords, delete the demo users, and read the privacy note about free AI providers in `README.md`.
