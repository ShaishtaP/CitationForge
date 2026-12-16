# Deploying CitationForge for free

Every service below has a free tier that needs **no credit card**. If a signup ever asks for one, stop and use a different option.

Do the steps in order: the database first, then the API, then the website, then connect them, then the Python service.

## 1. MongoDB Atlas (database)

1. Go to https://www.mongodb.com/cloud/atlas/register and sign up (Google or GitHub login is fine).
2. Create a cluster and pick **M0 (Free)**. Provider: AWS. Region: the one closest to you (e.g. Mumbai).
3. **Database user**: create a username and password. Save the password somewhere safe; you'll need it in step 5.
4. **Network Access**: add the IP address `0.0.0.0/0` ("allow access from anywhere").
   Render's free servers don't have a fixed IP, so this is needed. The database is still protected by the username and password.
5. Click **Connect → Drivers** and copy the connection string. Replace `<db_password>` with your password.
6. Paste it as `MONGODB_URI=...` into **both** `server/.env` and `retrieval/.env` (never into a file that gets committed).
7. Restart the server. Open http://localhost:5000/api/health: it should say `"database":"connected"`.

## 2. Render (Express API)

1. Go to https://render.com and sign up with GitHub.
2. **New → Web Service**, then connect the `CitationForge` repository (allow Render to access it).
3. Fill in:

   | Setting           | Value              |
   | ----------------- | ------------------ |
   | Name              | `citationforge-api` (or anything) |
   | Branch            | `main`             |
   | Root Directory    | `server`           |
   | Language          | Node               |
   | Build Command     | `npm ci`           |
   | Start Command     | `npm start`        |
   | Instance Type     | **Free**           |

4. **Environment variables**:
   - `MONGODB_URI` = your Atlas connection string
   - `CLIENT_ORIGIN` = `http://localhost:5173` for now (we change it in step 4)
   - `NODE_ENV` = `production`. Without it, the server can't tell visitors apart (they would all share one question limit), and anyone could save evaluation runs.
5. Under **Advanced**, set **Health Check Path** to `/api/health`.
6. Click **Create Web Service** and wait until it says **Live**.
7. Open `https://<your-service>.onrender.com/api/health`. You should see `"status":"ok"`.

## 3. Vercel (React website)

1. Go to https://vercel.com and sign up with GitHub (the **Hobby** plan is free).
2. **Add New → Project**, then import `CitationForge`.
3. Set **Root Directory** to `client`. Vercel detects **Vite** on its own.
4. Add the environment variable `VITE_API_URL` = `https://<your-service>.onrender.com` (no `/api` at the end).
5. Click **Deploy**. You get a URL like `https://citationforge-xyz.vercel.app`.

## 4. Connect the website and the API

1. In Render, open your service, go to **Environment**, and set `CLIENT_ORIGIN` to your Vercel URL.
2. Save. Render redeploys by itself.
3. Open your Vercel URL. After the server wakes up, the line under the tabs should stop saying it can't reach the server. (It only says **Ready** after step 5.)

## Good to know

- **Auto-deploy**: every `git push` to `main` redeploys both Render and Vercel.
- **Sleeping server**: Render's free tier sleeps after about 15 minutes without visitors. The first visit afterwards takes up to a minute, and the page shows "Waking up the free server…".
- **`VITE_` variables are baked in at build time.** If you change `VITE_API_URL` in Vercel, redeploy the site.
- **Python service**: it lives on Hugging Face Spaces (step 5). A free Space sleeps after 48 hours without visitors; the first question afterwards can take a minute or two while it wakes.

## 5. Hugging Face Spaces (Python retrieval service)

The Python service (search, embeddings, answers) runs in a free **Docker Space**: 2 CPUs and 16 GB of memory, no card. The recipe is [`retrieval/Dockerfile`](../retrieval/Dockerfile).

**a. Make a shared password.** The Space is public, so Python only answers requests that carry a secret key (otherwise anyone could use up your Groq quota). In a terminal, run:

```powershell
py -c "import secrets; print(secrets.token_urlsafe(32))"
```

Keep the printed value handy for steps b and d. It's a password: don't commit it or paste it into chat.

**b. Create the Space.**
1. Sign up at https://huggingface.co (free).
2. Click your avatar, then **New Space**. Name: `citationforge-retrieval`. SDK: **Docker**, template **Blank**. Hardware: **CPU basic (free)**. Visibility: **Public**.
3. In the Space, open **Settings → Variables and secrets** and add these as **secrets**:
   - `MONGODB_URI`: the same Atlas string as in your `.env` files
   - `GROQ_API_KEY`: your Groq key
   - `RETRIEVAL_API_KEY`: the value from step a

**c. Send the code to the Space.** A Space is its own git repository. Only the `retrieval/` folder goes there.
1. Create a token: avatar → **Settings → Access Tokens → Create new token**, type **Write**.
2. From the project folder, run these once (use your Hugging Face username):

   ```powershell
   git remote add space https://huggingface.co/spaces/<username>/citationforge-retrieval
   ```

   ```powershell
   git subtree push --prefix retrieval space main
   ```

   When git asks, the username is your Hugging Face username and the password is the token from step 1.
   If the push is refused ("rejected", because the new Space already has its own starter files), replace them with these two commands instead. They only overwrite the Space, never GitHub:

   ```powershell
   $sha = git subtree split --prefix retrieval main
   ```

   ```powershell
   git push space "${sha}:main" --force
   ```
3. The Space shows **Building** (the first build downloads packages and the model: about 5 minutes), then **Running**.
4. Open `https://<username>-citationforge-retrieval.hf.space/health`. You should see `"database":"connected"`, `"embedder":"bge-small-en-v1.5"` and `"llm":"groq (openai/gpt-oss-20b)"`.

**d. Point Render at it.** In Render → your service → **Environment**, add:
- `RETRIEVAL_URL` = `https://<username>-citationforge-retrieval.hf.space`
- `RETRIEVAL_API_KEY` = the value from step a

Render redeploys. Now the live site can answer questions, and its status line should say **Ready**. The two manuals are already in your Atlas database, so there is nothing to upload.

## 6. Check the live site

Open your Vercel URL and check:

1. The status line reaches **Ready**. Note how long it takes: the first visit wakes Render and the Space, so a minute or two is normal.
2. Click the example question about verification and validation. You should get an answer with page citations.
3. Click the cyber insurance example. It should say **Not answered**.
4. Open the **Evaluation** tab. The test results should be there.

**Updating the Space later:** after committing changes in `retrieval/`, run the `git subtree push` command from step c again.
