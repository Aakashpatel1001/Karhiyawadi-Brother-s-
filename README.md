# Kathiyawadi Brothers: stall dashboard

Sales, expenses, stock, recipes, production, daily closing, profit and reports in one app.
React and Tailwind in front, Django REST Framework behind, MySQL or Supabase (PostgreSQL) for the data.

## Set up (once)

1. Install **Python 3.10 or newer** from <https://www.python.org/downloads/>. On Windows, tick **Add Python to PATH**.
2. Install **MySQL Community Server 8** or newer from <https://dev.mysql.com/downloads/>. Remember the root password you choose.
   XAMPP includes an older MariaDB that may not work. Skip this step if you use Supabase.
3. Run the installer:
   - Windows: double-click `install.bat`
   - Mac or Linux: run `./install.sh` in a terminal
4. Choose where to keep your data: MySQL on this computer, or Supabase online. Enter its details, then choose a username and password for the dashboard.

You don't need Node.js. The screens are already built in `frontend/dist`.

## Start the app

Double-click `start.bat` (Windows) or run `./start.sh`. It opens <http://localhost:8000>. Keep the window open while you use the app.

### On your phone

1. Connect the phone and the computer to the same Wi-Fi, or connect the computer to the phone's hotspot.
2. Open the address shown in the start window, such as `http://192.168.1.5:8000`. It is also in Settings, Account.
3. In the browser menu, choose **Add to Home screen**.

If the phone can't connect, let Python through Windows Firewall for **private networks**. If you change Wi-Fi, restart the app.

The computer must be on and running the app. To use it without the computer, host it online (see below).

## First things to do in the app

1. **Settings, Prices**: set your selling prices. They start empty.
2. **Inventory, Record purchase**: enter the ingredients you buy.
3. **Products, Recipes and cost**: enter how much of each ingredient one batch needs.

Every day: record production, make bills, add expenses, record wastage, then close the day.

## How the money is counted

- **Net profit = sales − cost of items sold − running costs − wastage.**
- Buying ingredients adds to stock. It is not taken from profit until the food is sold or wasted, so nothing is counted twice.
- "Total expenses" shows everything paid for the business, stock included. That is why sales minus expenses is not the profit.
- Ingredient and product costs use a weighted average. Each bill keeps the price and cost from when it was made.
- If you sell before recording production, the cost is an estimate. It is corrected when you record the production.
- Personal spending lowers your cash or UPI, never the business profit.
- **Expected closing cash = opening cash + cash sales − cash expenses ± cash added or withdrawn.**

If you enter packaging or cups as an expense, don't also put them in recipes, or they will be counted twice.

## Backup

Settings, Backup and data, **Download backup**. Do it every week and keep a copy somewhere else.

### Restore a backup

This replaces everything in the app. Stop the app first, then in the `backend` folder run:

    .venv\Scripts\python manage.py restore_backup C:\path\to\backup.zip      (Windows)
    .venv/bin/python manage.py restore_backup /path/to/backup.zip            (Mac, Linux)

### Forgot the password

In the `backend` folder: `.venv\Scripts\python manage.py changepassword YOUR_USERNAME`

## Put it online with Vercel and Supabase

Vercel runs the app and Supabase (PostgreSQL) keeps the data. Vercel's free Hobby plan is for non-commercial use only, so a business needs Pro.

1. Create a project at <https://supabase.com>, in **Mumbai** to match `vercel.json`. Save the database password.
2. In Supabase, click **Connect** and copy the **Transaction pooler** connection string (port 6543). Vercel can't use the direct connection.
3. In Vercel, import this repository. Set **Root Directory** to the top folder (not `backend`) and leave the preset as **Django**.
4. Add these environment variables, then deploy:

| Name | Value |
| --- | --- |
| `DATABASE_URL` | The connection string. Leave `[YOUR-PASSWORD]` in it as it is |
| `DB_PASSWORD` | Your Supabase database password |
| `SECRET_KEY` | 50 or more random letters and numbers |
| `OWNER_USERNAME` | The username you want for the dashboard |
| `OWNER_PASSWORD` | A strong password, at least 8 characters |

The first deployment creates the tables and your login. After you have logged in, you can delete `OWNER_PASSWORD` from Vercel.
Every push to `main` updates the site. For your own domain, also add it to `ALLOWED_HOSTS`.

- Free Supabase projects are paused after a week without use. Open the Supabase dashboard to start yours again. Keep downloading backups.
- The app uses the database directly, not Supabase's web API. Each deployment closes the tables to that API. You can also turn the Data API off in Supabase.
- The app on your computer can use the same data: choose **Supabase** in the installer. If you already installed it with MySQL, download a backup first, delete `backend/.env`, run the installer again, then restore the backup.

## For developers

    backend/business/models.py        tables and relationships
    backend/business/services/        all calculations (stock, sales, production, money, reports)
    backend/business/api/             serializers, views, login
    backend/business/tests/           30 tests, run on MySQL and PostgreSQL
    frontend/src/pages/               one file per section

- Tests: `python manage.py test` in `backend` (the MySQL user must be allowed to create databases).
- Change the screens: `npm install`, then `npm run dev` in `frontend` with the backend running and `DEBUG=true` in `backend/.env`. Finish with `npm run build`.
- Put it on your own server: use Python and MySQL behind HTTPS. In `backend/.env` set `ALLOWED_HOSTS` to your domain, `CSRF_TRUSTED_ORIGINS=https://your-domain` and `USE_HTTPS=true`. Don't put it on the internet without HTTPS.
