"""PyFly — Flappy Bird-inspired desktop game with MySQL accounts and leaderboard."""
from __future__ import annotations

import hashlib
import hmac
import os
import random
import secrets
import sys
import tkinter as tk
from tkinter import messagebox

import mysql.connector
from mysql.connector import Error, IntegrityError
import pygame
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

DB_HOST = os.getenv("MYSQL_HOST", "127.0.0.1")
DB_PORT = int(os.getenv("MYSQL_PORT", "3306"))
DB_USER = os.getenv("MYSQL_USER", "root")
DB_PASSWORD = os.getenv("MYSQL_PASSWORD", "")
DB_NAME = os.getenv("MYSQL_DATABASE", "flappybird")

# Passwords are stored as PBKDF2 hashes, never as plaintext.
HASH_ITERATIONS = 260_000


def password_hash(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, HASH_ITERATIONS)
    return f"pbkdf2_sha256${HASH_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, iterations, salt_hex, digest_hex = stored.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        actual = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iterations)
        ).hex()
        return hmac.compare_digest(actual, digest_hex)
    except (ValueError, TypeError):
        return False


class Database:
    def __init__(self) -> None:
        self.connection = None
        self.cursor = None

    def connect(self) -> None:
        if not DB_PASSWORD:
            raise RuntimeError("MYSQL_PASSWORD is empty. Set it in your .env file.")
        # Create the configured database if it does not already exist.
        server = mysql.connector.connect(
            host=DB_HOST, port=DB_PORT, user=DB_USER, password=DB_PASSWORD
        )
        try:
            cur = server.cursor()
            # Database name is configuration, not user input; quote defensively.
            safe_name = DB_NAME.replace("`", "``")
            cur.execute(f"CREATE DATABASE IF NOT EXISTS `{safe_name}`")
            cur.close()
        finally:
            server.close()

        self.connection = mysql.connector.connect(
            host=DB_HOST, port=DB_PORT, user=DB_USER,
            password=DB_PASSWORD, database=DB_NAME,
        )
        self.cursor = self.connection.cursor()
        self.cursor.execute(
            """CREATE TABLE IF NOT EXISTS users (
                username VARCHAR(30) NOT NULL PRIMARY KEY,
                password_hash VARCHAR(255) NOT NULL,
                high_score INT NOT NULL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            ) ENGINE=InnoDB"""
        )
        self.connection.commit()

    def register(self, username: str, password: str) -> None:
        assert self.cursor and self.connection
        self.cursor.execute(
            "INSERT INTO users (username, password_hash, high_score) VALUES (%s, %s, 0)",
            (username, password_hash(password)),
        )
        self.connection.commit()

    def authenticate(self, username: str, password: str) -> bool:
        assert self.cursor
        self.cursor.execute(
            "SELECT password_hash FROM users WHERE username = %s", (username,)
        )
        row = self.cursor.fetchone()
        return bool(row and verify_password(password, row[0]))

    def high_score(self, username: str) -> int:
        assert self.cursor
        self.cursor.execute("SELECT high_score FROM users WHERE username = %s", (username,))
        row = self.cursor.fetchone()
        return int(row[0]) if row else 0

    def save_score(self, username: str, score: int) -> int:
        assert self.cursor and self.connection
        self.cursor.execute(
            "UPDATE users SET high_score = GREATEST(high_score, %s) WHERE username = %s",
            (score, username),
        )
        self.connection.commit()
        return self.high_score(username)

    def top_scores(self, limit: int = 5) -> list[tuple[str, int]]:
        assert self.cursor
        self.cursor.execute(
            "SELECT username, high_score FROM users ORDER BY high_score DESC, username ASC LIMIT %s",
            (limit,),
        )
        return [(str(name), int(score)) for name, score in self.cursor.fetchall()]

    def close(self) -> None:
        if self.cursor:
            self.cursor.close()
        if self.connection and self.connection.is_connected():
            self.connection.close()


def get_credentials() -> tuple[str, str, str] | None:
    result: dict[str, str] = {}
    root = tk.Tk()
    root.title("PyFly — Account")
    root.geometry("380x250")
    root.resizable(False, False)

    tk.Label(root, text="Welcome to PyFly", font=("Arial", 18, "bold")).pack(pady=(18, 12))
    form = tk.Frame(root)
    form.pack(padx=24, fill="x")
    tk.Label(form, text="Username").grid(row=0, column=0, sticky="w", pady=7)
    username_entry = tk.Entry(form, width=27)
    username_entry.grid(row=0, column=1, pady=7)
    tk.Label(form, text="Password").grid(row=1, column=0, sticky="w", pady=7)
    password_entry = tk.Entry(form, width=27, show="*")
    password_entry.grid(row=1, column=1, pady=7)
    status = tk.Label(root, text="Log in or create an account.", fg="#444")
    status.pack(pady=5)

    def validate() -> tuple[str, str] | None:
        username, password = username_entry.get().strip(), password_entry.get()
        if not username or not password:
            status.config(text="Both fields are required.", fg="red")
            return None
        if len(username) > 30 or any(ch.isspace() for ch in username):
            status.config(text="Username: 1–30 characters, no spaces.", fg="red")
            return None
        if len(password) < 8:
            status.config(text="Password must be at least 8 characters.", fg="red")
            return None
        return username, password

    def login() -> None:
        credentials = validate()
        if credentials:
            result["username"], result["password"] = credentials
            result["mode"] = "login"
            root.destroy()

    def register() -> None:
        credentials = validate()
        if credentials:
            result["username"], result["password"] = credentials
            result["mode"] = "register"
            root.destroy()

    buttons = tk.Frame(root)
    buttons.pack(pady=8)
    tk.Button(buttons, text="Login", width=12, command=login).pack(side="left", padx=6)
    tk.Button(buttons, text="Register", width=12, command=register).pack(side="left", padx=6)
    root.protocol("WM_DELETE_WINDOW", root.destroy)
    root.mainloop()
    if not result:
        return None
    return result["username"], result["password"], result["mode"]


WIDTH, HEIGHT = 500, 500
WHITE = (255, 255, 255)
PIPE = (211, 253, 117)


def load_assets() -> tuple[pygame.Surface, pygame.Surface]:
    bg_path = os.path.join(BASE_DIR, "assets", "BG1.png")
    bird_path = os.path.join(BASE_DIR, "assets", "bluebird-upflap.png")
    if os.path.isfile(bg_path):
        background = pygame.transform.scale(pygame.image.load(bg_path).convert(), (WIDTH, HEIGHT))
    else:
        background = pygame.Surface((WIDTH, HEIGHT))
        background.fill((105, 190, 235))
        pygame.draw.rect(background, (220, 240, 180), (0, 420, WIDTH, 80))
    if os.path.isfile(bird_path):
        bird = pygame.image.load(bird_path).convert_alpha()
        bird = pygame.transform.scale(bird, (44, 34))
    else:
        bird = pygame.Surface((44, 34), pygame.SRCALPHA)
        pygame.draw.ellipse(bird, (255, 220, 40), (2, 3, 38, 27))
        pygame.draw.circle(bird, WHITE, (31, 11), 6)
        pygame.draw.circle(bird, (20, 20, 20), (33, 11), 2)
        pygame.draw.polygon(bird, (240, 120, 30), [(38, 17), (44, 20), (38, 23)])
    return background, bird


def draw_pipes(screen: pygame.Surface, x: int, gap_y: int, pipe_width: int, gap: int) -> None:
    pygame.draw.rect(screen, PIPE, (x, 0, pipe_width, gap_y))
    pygame.draw.rect(screen, PIPE, (x, gap_y + gap, pipe_width, HEIGHT - (gap_y + gap)))


def show_leaderboard(screen: pygame.Surface, font: pygame.font.Font, db: Database) -> None:
    rows = db.top_scores()
    overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 190))
    screen.blit(overlay, (0, 0))
    title = font.render("TOP 5 PLAYERS", True, WHITE)
    screen.blit(title, title.get_rect(center=(WIDTH // 2, 100)))
    for index, (name, score) in enumerate(rows, start=1):
        line = pygame.font.Font(None, 30).render(f"{index}. {name[:20]}  —  {score}", True, WHITE)
        screen.blit(line, line.get_rect(center=(WIDTH // 2, 160 + index * 42)))
    hint = pygame.font.Font(None, 24).render("Press any key to return", True, WHITE)
    screen.blit(hint, hint.get_rect(center=(WIDTH // 2, 430)))
    pygame.display.flip()
    waiting = True
    while waiting:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.event.post(event)
                return
            if event.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
                waiting = False


def run_game(db: Database, username: str) -> None:
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption(f"PyFly — {username}")
    clock = pygame.time.Clock()
    background, bird_image = load_assets()
    score_font = pygame.font.Font(None, 34)
    title_font = pygame.font.Font(None, 52)
    info_font = pygame.font.Font(None, 27)

    best = db.high_score(username)
    running = True
    state = "ready"
    score = 0
    bird_y = 250.0
    velocity = 0.0
    pipe_x = float(WIDTH)
    pipe_width, gap = 70, 165
    gap_y = random.randint(130, 300)
    passed = False

    while running:
        dt = min(clock.tick(60) / 1000.0, 0.04)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif state in ("ready", "over") and event.key == pygame.K_l:
                    show_leaderboard(screen, title_font, db)
                elif state in ("ready", "over") and event.key == pygame.K_SPACE:
                    score, bird_y, velocity = 0, 250.0, 0.0
                    pipe_x, gap_y, passed = float(WIDTH), random.randint(130, 300), False
                    state = "playing"
                elif state == "playing" and event.key == pygame.K_SPACE:
                    velocity = -330.0

        if not running:
            break
        if state == "playing":
            velocity += 900.0 * dt
            bird_y += velocity * dt
            pipe_x -= 220.0 * dt
            bird_rect = pygame.Rect(55, int(bird_y), 36, 28)
            top_pipe = pygame.Rect(int(pipe_x), 0, pipe_width, gap_y)
            bottom_pipe = pygame.Rect(int(pipe_x), gap_y + gap, pipe_width, HEIGHT - gap_y - gap)
            hit = bird_y < 0 or bird_y + 28 > HEIGHT or bird_rect.colliderect(top_pipe) or bird_rect.colliderect(bottom_pipe)
            if hit:
                best = db.save_score(username, score)  # Exactly once, on transition to game-over.
                state = "over"
            if not passed and pipe_x + pipe_width < 55:
                score += 1
                passed = True
            if pipe_x + pipe_width < 0:
                pipe_x, gap_y, passed = float(WIDTH), random.randint(110, 300), False

        screen.blit(background, (0, 0))
        if state == "playing":
            draw_pipes(screen, int(pipe_x), gap_y, pipe_width, gap)
        bird_rect = bird_image.get_rect(topleft=(55, int(bird_y)))
        screen.blit(bird_image, bird_rect)
        score_surface = score_font.render(f"Score: {score}", True, WHITE)
        screen.blit(score_surface, (12, 12))
        best_surface = info_font.render(f"Best: {best}", True, WHITE)
        screen.blit(best_surface, (12, 48))

        if state == "ready":
            title = title_font.render("PYFLY", True, WHITE)
            screen.blit(title, title.get_rect(center=(WIDTH // 2, 150)))
            for i, line in enumerate(("SPACE — Start / flap", "L — Leaderboard", "ESC — Exit")):
                item = info_font.render(line, True, WHITE)
                screen.blit(item, item.get_rect(center=(WIDTH // 2, 235 + i * 38)))
        elif state == "over":
            title = title_font.render("GAME OVER", True, (200, 35, 35))
            screen.blit(title, title.get_rect(center=(WIDTH // 2, 190)))
            line = info_font.render(f"Score: {score}    Personal best: {best}", True, WHITE)
            screen.blit(line, line.get_rect(center=(WIDTH // 2, 250)))
            hint = info_font.render("SPACE — Play again    L — Leaderboard    ESC — Exit", True, WHITE)
            screen.blit(hint, hint.get_rect(center=(WIDTH // 2, 310)))
        pygame.display.flip()
    pygame.quit()


def main() -> int:
    credentials = get_credentials()
    if not credentials:
        return 0
    username, password, mode = credentials
    db = Database()
    try:
        db.connect()
        if mode == "register":
            try:
                db.register(username, password)
            except IntegrityError:
                messagebox.showerror("Registration failed", "That username is already registered.")
                return 1
            messagebox.showinfo("Account created", "Registration successful. You are now logged in.")
        elif not db.authenticate(username, password):
            messagebox.showerror("Login failed", "Incorrect username or password.")
            return 1
        run_game(db, username)
        return 0
    except (Error, RuntimeError, ValueError) as exc:
        try:
            messagebox.showerror("PyFly error", str(exc))
        except tk.TclError:
            print(f"PyFly error: {exc}", file=sys.stderr)
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
