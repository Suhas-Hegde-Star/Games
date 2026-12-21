import pygame
import random
import math

pygame.init()

# Screen
WIDTH, HEIGHT = 900, 600
screen = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("Mini Brawl Stars")

clock = pygame.time.Clock()
font = pygame.font.SysFont("Arial", 25)

# Colors
BLUE = (40, 120, 255)
RED = (255, 60, 60)
WHITE = (255, 255, 255)
BLACK = (20, 20, 20)
GREEN = (50, 220, 70)
YELLOW = (255, 220, 0)

# Player
player = pygame.Rect(420, 280, 40, 40)
player_speed = 5
health = 100

# Enemies and bullets
enemies = []
bullets = []
enemy_bullets = []

score = 0
running = True
spawn_timer = 0

def draw_text(text, x, y, color=WHITE):
    img = font.render(text, True, color)
    screen.blit(img, (x, y))

while running:
    clock.tick(60)
    screen.fill((45, 130, 65))

    # Events
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False

        if event.type == pygame.MOUSEBUTTONDOWN:
            mx, my = pygame.mouse.get_pos()

            dx = mx - player.centerx
            dy = my - player.centery
            distance = math.hypot(dx, dy)

            if distance > 0:
                bullets.append([
                    player.centerx,
                    player.centery,
                    dx / distance * 9,
                    dy / distance * 9
                ])

    keys = pygame.key.get_pressed()

    # Player movement
    if keys[pygame.K_w] or keys[pygame.K_UP]:
        player.y -= player_speed
    if keys[pygame.K_s] or keys[pygame.K_DOWN]:
        player.y += player_speed
    if keys[pygame.K_a] or keys[pygame.K_LEFT]:
        player.x -= player_speed
    if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
        player.x += player_speed

    player.clamp_ip(screen.get_rect())

    # Spawn enemies
    spawn_timer += 1
    if spawn_timer > 60:
        enemies.append(pygame.Rect(
            random.randint(0, WIDTH - 40),
            random.randint(0, HEIGHT - 40),
            40, 40
        ))
        spawn_timer = 0

    # Move enemies towards player
    for enemy in enemies[:]:
        dx = player.centerx - enemy.centerx
        dy = player.centery - enemy.centery
        distance = math.hypot(dx, dy)

        if distance > 0:
            enemy.x += int(dx / distance * 2)
            enemy.y += int(dy / distance * 2)

        if enemy.colliderect(player):
            health -= 0.3

        pygame.draw.rect(screen, RED, enemy)

    # Player bullets
    for bullet in bullets[:]:
        bullet[0] += bullet[2]
        bullet[1] += bullet[3]

        pygame.draw.circle(
            screen, YELLOW,
            (int(bullet[0]), int(bullet[1])), 7
        )

        if not screen.get_rect().collidepoint(
            int(bullet[0]), int(bullet[1])
        ):
            bullets.remove(bullet)
            continue

        for enemy in enemies[:]:
            if enemy.collidepoint(bullet[0], bullet[1]):
                enemies.remove(enemy)
                if bullet in bullets:
                    bullets.remove(bullet)
                score += 1
                break

    # Draw player
    pygame.draw.rect(screen, BLUE, player)

    # Health bar
    pygame.draw.rect(screen, RED, (20, 20, 200, 20))
    pygame.draw.rect(
        screen, GREEN,
        (20, 20, max(0, int(health * 2)), 20)
    )

    draw_text("Score: " + str(score), 20, 50)
    draw_text("WASD / Arrow Keys = Move", 20, 540)
    draw_text("Mouse Click = Shoot", 20, 565)

    # Game over
    if health <= 0:
        screen.fill(BLACK)
        draw_text("GAME OVER!", 360, 250, RED)
        draw_text("Final Score: " + str(score), 360, 300)
        pygame.display.update()
        pygame.time.wait(3000)
        running = False

    pygame.display.update()

pygame.quit()