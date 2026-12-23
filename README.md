# PyFly

A Python desktop arcade game inspired by Flappy Bird. It uses Pygame for gameplay, Tkinter for account login/registration, and MySQL for persistent accounts, personal high scores, and a top-five leaderboard.

## Features

- Account registration and login
- Passwords stored as salted PBKDF2-HMAC-SHA256 hashes
- Parameterized SQL statements for user-controlled values
- Per-account high-score persistence
- Top-five leaderboard
- Restartable game loop and one score update per completed run
- Optional image assets; built-in fallback artwork is used when they are absent

## Requirements

- Python 3.10 or newer
- MySQL Server running locally or on a reachable host
- Tkinter (usually included with desktop Python installations)

## Setup

1. Create and activate a virtual environment.
2. Install dependencies:

   ```bash
   python -m pip install -r requirements.txt
   ```

3. Copy `.env.example` to `.env` and set the MySQL username/password. Do not commit `.env`.
4. Ensure the configured MySQL account can create a database and tables. On first launch, PyFly creates the configured database (default: `flappybird`) and its `users` table.
5. Optional: put your original image files in `assets/` using these exact names:
   - `assets/BG1.png`
   - `assets/bluebird-upflap.png`

   If either image is missing, PyFly uses simple fallback graphics. No external font file is required.
6. Run:

   ```bash
   python main.py
   ```

## Controls

- `SPACE`: start / flap / play again
- `L`: show the leaderboard from the ready or game-over screen
- `ESC`: exit

## Database note

This version creates a new `users` table and does not modify or migrate the old `table1` table from the original project. Existing accounts in `table1` will need to register again in this version. This avoids treating the old plaintext-password records as secure hashed credentials.

## Security and scope

Database credentials are read from `.env`; user-entered values are passed through parameterized SQL queries. Passwords are hashed before storage. This is a small local project, not a production authentication service: use a dedicated, least-privilege MySQL account rather than a privileged root account where possible.
