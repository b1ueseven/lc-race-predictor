# Putting the coach app online (Supabase + Vercel)

Two free accounts, about 20 minutes. Passwords and keys go straight into
the Supabase and Vercel screens; they never need to be sent to anyone.

Note: Vercel's free Hobby plan is for non-commercial use. It's fine for
your own team's trial; switch the team to Pro before selling the app.

## 1. Supabase (the database)

1. Go to https://supabase.com and choose **Start your project**, then
   **Continue with GitHub**.
2. Create an organization (any name, Free plan), then **New project**:
   - Name: `coach-app`
   - Database password: use **Generate a password**, and save it in your
     password manager.
   - Region: **West US (Oregon)** (closest to Spokane).
3. When the project is ready, click **Connect** at the top. Under
   **Connection String**, choose **Transaction pooler** (port 6543) and
   copy the URI. Replace `[YOUR-PASSWORD]` with the password from step 2.
   Keep this string for step 2.4 below.

## 2. Vercel (runs the app)

1. Merge the coach app pull request into `main` first: Vercel deploys `main`.
2. Go to https://vercel.com/signup, choose **Hobby**, then **Continue
   with GitHub**, and allow access to `lc-race-predictor`.
3. **Add New > Project**, import `lc-race-predictor`. This first project
   is the API:
   - Project name: `coach-api`
   - Root Directory: leave as the repository root
   - Framework Preset: FastAPI (should be detected; pick it if not)
   - Install Command: leave the default (`pip install -r requirements.txt`)
4. Open **Environment Variables** and add:
   - `DATABASE_URL`: the Supabase string from step 1.3
   - `SECRET_KEY`: a long random string (at least 40 characters, for
     example a generated password from your password manager)
   - `TRAINING_KEY`: another long random string
   - `SIGNUP_CODE` (optional): an invite code needed to set up a new team.
     Leave it out to let anyone with the address set up a team. Keep it set
     after opening founding team requests: they replace it while they're on.
   - `OWNER_EMAIL`: the email you log in with. It gives you, and nobody else, the
     Founding Teams page, where you open sign-up and approve teams. Use an
     email that already has your account.
   - `CRON_SECRET` (optional): a random string of at least 16 letters and
     numbers. With it, only Vercel can start the weekly calendar check.
5. **Deploy**. When it finishes, open the URL it shows and add `/health`
   to the end: you should see `{"ok":true}`. If it shows `"ok":false`, the
   `problem` line says which setting to fix (Settings > Environment
   Variables, then Deployments > ... > Redeploy). Copy the base URL (like
   `https://coach-api-xyz.vercel.app`).
6. **Add New > Project** again, import the same repository. This one is
   the website:
   - Project name: `coach-web`
   - Root Directory: click **Edit** and choose `web`
   - Framework Preset: Next.js
   - Environment Variable `API_URL`: the API base URL from step 5
7. **Deploy**. The `coach-web` URL is the app: open it and choose **Set
   up a team**.

Optional, for speed: in `coach-api` > Settings > Functions, set the
region to **Portland, USA (West) - pdx1** to sit next to the database.

## 3. Email (password resets)

Needs a domain you own, since coaches' mail systems only trust mail from a real one. Until all three settings
below are in place, no email is sent and the login page sends coaches to their head coach instead.

1. Go to https://resend.com and sign up (Free plan: 3,000 emails a month, up to 100 a day).
2. **Domains > Add Domain**, and enter the domain. If its DNS is at Vercel, **Auto Configure** adds the records;
   otherwise copy the records shown to wherever the domain was bought. Wait until it says **Verified**. Leave open
   and click tracking off: click tracking rewrites the reset link.
3. **API Keys > Create API Key**, with **Sending access** only. Copy it.
4. In Vercel, `coach-api` > Settings > Environment Variables, for Production:
   - `RESEND_API_KEY`: the key from step 3
   - `EMAIL_FROM`: the sender on that domain, such as `Gressen <hello@gressen.app>`
   - `APP_URL`: the web app's address, such as `https://gressen.app`, with `https://`
5. **Deployments > ... > Redeploy** `coach-api`. The login page now shows **Forgot Password?**. Try it with your own
   email. If nothing arrives, look for "Email not sent" in the `coach-api` logs, then at Resend's **Emails** page.

## If a deployment is refused

"Deployment rate limited — retry in 24 hours" on a pull request is Vercel's daily limit on the free plan (100
deployments), not a fault in the code. Every push and every merge uses two, one each for `coach-api` and `coach-web`.
The old red checks stay red after the limit clears; the next push or merge tries again. If a merge to `main` was
refused, the live app stays on the version before it until the next deployment of `main`.
