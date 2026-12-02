"""
This is our main driver file. It is responsible for handling user input and displaying the current GameState object.
"""

import math
import pygame as p
import ChessEngine, SmartMoveFinder
from multiprocessing import Process, Queue

# ---------------------------------------------------------------- layout
DIMENSION = 8  # dimensions of a chess board are 8x8
SQ_SIZE = 64
BOARD_WIDTH = BOARD_HEIGHT = SQ_SIZE * DIMENSION
MARGIN = 24
BOARD_X, BOARD_Y = MARGIN, MARGIN
PANEL_GAP = 20
PANEL_WIDTH = 280
PANEL_X = BOARD_X + BOARD_WIDTH + PANEL_GAP
WINDOW_WIDTH = PANEL_X + PANEL_WIDTH + MARGIN
WINDOW_HEIGHT = BOARD_Y + BOARD_HEIGHT + MARGIN
MAX_FPS = 60

# ---------------------------------------------------------------- theme
BG = (24, 25, 30)
PANEL = (34, 36, 43)
PANEL_ACTIVE = (44, 47, 56)
PANEL_ROW_ALT = (39, 41, 49)
TEXT = (232, 233, 237)
TEXT_MUTED = (140, 144, 156)
ACCENT = (240, 196, 92)
LIGHT_SQ = (233, 228, 212)
DARK_SQ = (110, 139, 163)
SELECTED = (246, 211, 101, 150)
LAST_MOVE = (246, 211, 101, 95)
MOVE_HINT = (20, 30, 40, 70)
CHECK = (229, 72, 77)

PIECE_VALUES = {'p': 1, 'N': 3, 'B': 3, 'R': 5, 'Q': 9, 'K': 0}
CAPTURE_HIDE_AT = 0.95  # animation progress at which the captured piece disappears
PIECE_ORDER = {'Q': 0, 'R': 1, 'B': 2, 'N': 3, 'p': 4, 'K': 5}

IMAGES = {}
SHADOWS = {}
MINI_IMAGES = {}
FONTS = {}

# set once in main() so drawing functions can show whether each side is human or computer
PLAYERS = {'w': True, 'b': False}


def loadImages():
    """Load, scale and pre-render piece images (with a soft drop shadow). Called once."""
    pieces = ['wp', 'wR', 'wN', 'wB', 'wK', 'wQ', 'bp', 'bR', 'bN', 'bB', 'bK', 'bQ']
    for piece in pieces:
        raw = p.image.load("images/" + piece + ".png").convert_alpha()
        img = p.transform.smoothscale(raw, (SQ_SIZE, SQ_SIZE))
        IMAGES[piece] = img
        mask = p.mask.from_surface(img)
        SHADOWS[piece] = mask.to_surface(setcolor=(0, 0, 0, 55), unsetcolor=(0, 0, 0, 0))
        MINI_IMAGES[piece] = p.transform.smoothscale(raw, (22, 22))


def loadFonts():
    family = "helveticaneue,helvetica,segoeui,arial"
    FONTS['title'] = p.font.SysFont(family, 22, bold=True)
    FONTS['name'] = p.font.SysFont(family, 16, bold=True)
    FONTS['body'] = p.font.SysFont(family, 14)
    FONTS['small'] = p.font.SysFont(family, 12)
    FONTS['coord'] = p.font.SysFont(family, 12, bold=True)
    FONTS['big'] = p.font.SysFont(family, 34, bold=True)


def squareAt(pos):
    """Return (row, col) for a screen position, or None when it is off the board."""
    x, y = pos[0] - BOARD_X, pos[1] - BOARD_Y
    if 0 <= x < BOARD_WIDTH and 0 <= y < BOARD_HEIGHT:
        return y // SQ_SIZE, x // SQ_SIZE
    return None


def squareRect(r, c):
    return p.Rect(BOARD_X + c * SQ_SIZE, BOARD_Y + r * SQ_SIZE, SQ_SIZE, SQ_SIZE)


def main():
    p.init()
    screen = p.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT))
    p.display.set_caption("Python Chess")
    clock = p.time.Clock()
    loadImages()  # only do this once, before the while loop
    loadFonts()
    p.display.set_icon(IMAGES['wN'])
    gs = ChessEngine.GameState()
    validMoves = gs.getValidMoves()
    moveMade = False  # flag variable for when a move is made
    animate = False  # flag variable for when we should animate a move
    running = True
    sqSelected = ()  # no square is selected, keep track of the last click of the user (tuple: (row, col))
    playerClicks = []  # keep track of player clicks (two tuples: [(6, 4), (4, 4)])
    gameOver = False
    playerOne = True  # If a Human is playing white, then this will be True. If an AI is playing, then false
    playerTwo = False  # Same as above for black
    PLAYERS['w'], PLAYERS['b'] = playerOne, playerTwo
    AIThinking = False
    moveFinderProcess = None
    moveUndone = False
    while running:
        humanTurn = (gs.whiteToMove and playerOne) or (not gs.whiteToMove and playerTwo)
        for e in p.event.get():
            if e.type == p.QUIT:
                running = False
            # mouse handler
            elif e.type == p.MOUSEBUTTONDOWN:
                if not gameOver:
                    square = squareAt(p.mouse.get_pos())
                    if square is None or sqSelected == square:  # clicked off the board or the same square twice
                        sqSelected = ()  # deselect
                        playerClicks = []  # clear player clicks
                    else:
                        sqSelected = square
                        playerClicks.append(sqSelected)  # append for both 1st and 2nd clicks
                    if len(playerClicks) == 2 and humanTurn:  # after 2nd click
                        move = ChessEngine.Move(playerClicks[0], playerClicks[1], gs.board)
                        for i in range(len(validMoves)):
                            if move == validMoves[i]:
                                gs.makeMove(validMoves[i])
                                moveMade = True
                                animate = True
                                sqSelected = ()  # reset user clicks
                                playerClicks = []
                        if not moveMade:
                            playerClicks = [sqSelected]
            # key handlers
            elif e.type == p.KEYDOWN:
                if e.key == p.K_z:  # undo when 'z' is pressed
                    gs.undoMove()
                    sqSelected = ()
                    playerClicks = []
                    moveMade = True
                    animate = False
                    gameOver = False
                    if AIThinking:
                        moveFinderProcess.terminate()
                        AIThinking = False
                    moveUndone = True
                if e.key == p.K_r:  # reset the board when 'r' is pressed
                    gs = ChessEngine.GameState()
                    validMoves = gs.getValidMoves()
                    sqSelected = ()
                    playerClicks = []
                    moveMade = False
                    animate = False
                    gameOver = False
                    if AIThinking:
                        moveFinderProcess.terminate()
                        AIThinking = False
                    moveUndone = False  # a fresh game: let the AI move if it plays white

        # AI move finder
        if not gameOver and not humanTurn and not moveUndone:
            if not AIThinking:
                AIThinking = True
                returnQueue = Queue()  # used to pass data between threads
                moveFinderProcess = Process(target=SmartMoveFinder.findBestMove, args=(gs, validMoves, returnQueue))
                moveFinderProcess.start()  # call findBestMove(gs, validMoves, returnQueue)

            if not moveFinderProcess.is_alive():
                AIMove = returnQueue.get()
                if AIMove is None:
                    AIMove = SmartMoveFinder.findRandomMove(validMoves)
                gs.makeMove(AIMove)
                moveMade = True
                animate = True
                AIThinking = False

        if moveMade:
            validMoves = gs.getValidMoves()  # also refreshes gs.inCheck for the side to move
            if animate:
                animateMove(gs.moveLog[-1], screen, gs, clock)
            moveMade = False
            animate = False
            moveUndone = False

        drawGameState(screen, gs, validMoves, sqSelected, AIThinking)

        if gs.checkmate or gs.stalemate:
            gameOver = True
            if gs.stalemate:
                drawEndGameText(screen, "Stalemate", "It's a draw")
            else:
                drawEndGameText(screen, "Checkmate", "Black wins" if gs.whiteToMove else "White wins")

        clock.tick(MAX_FPS)
        p.display.flip()


# ---------------------------------------------------------------- drawing

def drawGameState(screen, gs, validMoves, sqSelected, AIThinking=False, hidden=None):
    """Responsible for all the graphics within a current game state."""
    screen.fill(BG)
    drawBoard(screen)
    drawLastMove(screen, gs)
    drawCheck(screen, gs)
    highlightSquares(screen, gs, validMoves, sqSelected)
    drawPieces(screen, gs.board, hidden)
    drawCoordinates(screen)
    drawMoveHints(screen, gs, validMoves, sqSelected)
    drawPanel(screen, gs, AIThinking)


def drawBoard(screen):
    """Draw the squares on the board. The top left square is always light."""
    frame = p.Rect(BOARD_X - 6, BOARD_Y - 6, BOARD_WIDTH + 12, BOARD_HEIGHT + 12)
    p.draw.rect(screen, (14, 15, 18), frame.move(0, 4), border_radius=10)  # drop shadow
    p.draw.rect(screen, PANEL, frame, border_radius=10)
    for r in range(DIMENSION):
        for c in range(DIMENSION):
            color = LIGHT_SQ if (r + c) % 2 == 0 else DARK_SQ
            p.draw.rect(screen, color, squareRect(r, c))


def fillSquare(screen, r, c, rgba):
    s = p.Surface((SQ_SIZE, SQ_SIZE), p.SRCALPHA)
    s.fill(rgba)
    screen.blit(s, squareRect(r, c))


def drawLastMove(screen, gs):
    if gs.moveLog:
        m = gs.moveLog[-1]
        fillSquare(screen, m.startRow, m.startCol, LAST_MOVE)
        fillSquare(screen, m.endRow, m.endCol, LAST_MOVE)


def drawCheck(screen, gs):
    """Red radial glow under the king that is in check."""
    if not gs.inCheck:
        return
    r, c = gs.whiteKingLocation if gs.whiteToMove else gs.blackKingLocation
    glow = p.Surface((SQ_SIZE, SQ_SIZE), p.SRCALPHA)
    center = SQ_SIZE // 2
    for radius in range(center, 0, -2):
        alpha = int(210 * (1 - radius / center) ** 0.6)
        p.draw.circle(glow, (*CHECK, alpha), (center, center), radius)
    screen.blit(glow, squareRect(r, c))


def highlightSquares(screen, gs, validMoves, sqSelected):
    """Highlight the selected square if it holds a piece that can move."""
    if sqSelected != ():
        r, c = sqSelected
        if gs.board[r][c][0] == ('w' if gs.whiteToMove else 'b'):
            fillSquare(screen, r, c, SELECTED)


def drawMoveHints(screen, gs, validMoves, sqSelected):
    """Dots on empty target squares, rings on capture targets."""
    if sqSelected == ():
        return
    r, c = sqSelected
    if gs.board[r][c][0] != ('w' if gs.whiteToMove else 'b'):
        return
    hover = squareAt(p.mouse.get_pos())
    for move in validMoves:
        if move.startRow == r and move.startCol == c:
            s = p.Surface((SQ_SIZE, SQ_SIZE), p.SRCALPHA)
            center = (SQ_SIZE // 2, SQ_SIZE // 2)
            if hover == (move.endRow, move.endCol):
                s.fill((*ACCENT, 70))
            if move.isCapture:
                p.draw.circle(s, MOVE_HINT, center, SQ_SIZE // 2 - 1, 6)
            else:
                p.draw.circle(s, MOVE_HINT, center, SQ_SIZE // 7)
            screen.blit(s, squareRect(move.endRow, move.endCol))


def drawCoordinates(screen):
    font = FONTS['coord']
    for i in range(DIMENSION):
        # ranks down the left edge
        color = DARK_SQ if i % 2 == 0 else LIGHT_SQ
        label = font.render(str(8 - i), True, color)
        screen.blit(label, squareRect(i, 0).move(4, 3))
        # files along the bottom edge
        color = LIGHT_SQ if i % 2 == 0 else DARK_SQ
        label = font.render("abcdefgh"[i], True, color)
        rect = squareRect(7, i)
        screen.blit(label, (rect.right - label.get_width() - 4, rect.bottom - label.get_height() - 2))


def drawPiece(screen, piece, x, y):
    screen.blit(SHADOWS[piece], (x + 1, y + 3))
    screen.blit(IMAGES[piece], (x, y))


def drawPieces(screen, board, hidden=None):
    """Draw the pieces on the board using the current GameState.board. `hidden` is a square to skip."""
    for r in range(DIMENSION):
        for c in range(DIMENSION):
            piece = board[r][c]
            if piece != "--" and (r, c) != hidden:
                rect = squareRect(r, c)
                drawPiece(screen, piece, rect.x, rect.y)


# ---------------------------------------------------------------- side panel

def capturedBy(gs, color):
    """Pieces captured by `color`, sorted most valuable first."""
    pieces = [m.pieceCaptured for m in gs.moveLog if m.pieceCaptured != '--' and m.pieceMoved[0] == color]
    return sorted(pieces, key=lambda pc: PIECE_ORDER[pc[1]])


def boardMaterial(gs, color):
    """Total value of `color`'s pieces still on the board (counts promotions)."""
    return sum(PIECE_VALUES[pc[1]] for row in gs.board for pc in row if pc[0] == color)


def drawPlayerCard(screen, gs, rect, color, AIThinking):
    active = (gs.whiteToMove and color == 'w') or (not gs.whiteToMove and color == 'b')
    gameOver = gs.checkmate or gs.stalemate
    p.draw.rect(screen, PANEL_ACTIVE if active and not gameOver else PANEL, rect, border_radius=10)
    if active and not gameOver:
        p.draw.rect(screen, ACCENT, p.Rect(rect.x, rect.y + 10, 4, rect.height - 20), border_radius=2)

    # king avatar
    avatar = MINI_IMAGES[color + 'K']
    avatarBg = p.Rect(rect.x + 14, rect.y + 12, 34, 34)
    p.draw.rect(screen, LIGHT_SQ if color == 'w' else DARK_SQ, avatarBg, border_radius=8)
    screen.blit(avatar, avatar.get_rect(center=avatarBg.center))

    name = FONTS['name'].render("White" if color == 'w' else "Black", True, TEXT)
    screen.blit(name, (rect.x + 58, rect.y + 10))
    role = "Human" if PLAYERS[color] else "Computer"
    if active and not gameOver:
        if AIThinking and not PLAYERS[color]:
            dots = "." * (1 + (p.time.get_ticks() // 350) % 3)
            role = "Thinking" + dots
        else:
            role += "  ·  to move"
    roleText = FONTS['small'].render(role, True, ACCENT if active and not gameOver else TEXT_MUTED)
    screen.blit(roleText, (rect.x + 58 + name.get_width() + 8, rect.y + 13))

    # captured pieces + material advantage
    x = rect.x + 56
    y = rect.y + 32
    for pc in capturedBy(gs, color):
        screen.blit(MINI_IMAGES[pc], (x, y))
        x += 13
    myMaterial = boardMaterial(gs, color)
    other = 'b' if color == 'w' else 'w'
    theirMaterial = boardMaterial(gs, other)
    if myMaterial > theirMaterial:
        adv = FONTS['small'].render("+" + str(myMaterial - theirMaterial), True, TEXT_MUTED)
        screen.blit(adv, (x + 12, y + 4))


def drawMoveLog(screen, gs, rect):
    p.draw.rect(screen, PANEL, rect, border_radius=10)
    header = FONTS['small'].render("MOVES", True, TEXT_MUTED)
    screen.blit(header, (rect.x + 14, rect.y + 10))

    rowH = 24
    top = rect.y + 32
    visibleRows = (rect.bottom - 8 - top) // rowH
    moveLog = gs.moveLog
    rows = [(i // 2 + 1, moveLog[i], moveLog[i + 1] if i + 1 < len(moveLog) else None)
            for i in range(0, len(moveLog), 2)]
    if not rows:
        empty = FONTS['body'].render("Make the first move", True, TEXT_MUTED)
        screen.blit(empty, empty.get_rect(center=(rect.centerx, rect.y + rect.height // 2)))
        return
    start = max(0, len(rows) - visibleRows)  # auto-scroll to the latest move
    colNum, colW, colB = rect.x + 14, rect.x + 58, rect.x + 158
    for idx, (num, wMove, bMove) in enumerate(rows[start:]):
        y = top + idx * rowH
        if (start + idx) % 2 == 1:
            p.draw.rect(screen, PANEL_ROW_ALT, p.Rect(rect.x + 6, y, rect.width - 12, rowH), border_radius=6)
        isLast = start + idx == len(rows) - 1
        screen.blit(FONTS['body'].render(str(num) + ".", True, TEXT_MUTED), (colNum, y + 4))
        for move, x, isLatest in ((wMove, colW, isLast and bMove is None), (bMove, colB, isLast and bMove is not None)):
            if move is None:
                continue
            label = FONTS['body'].render(str(move), True, TEXT)
            if isLatest:
                pill = p.Rect(x - 6, y + 2, label.get_width() + 12, rowH - 4)
                p.draw.rect(screen, ACCENT, pill, border_radius=6)
                label = FONTS['body'].render(str(move), True, BG)
            screen.blit(label, (x, y + 4))


def drawPanel(screen, gs, AIThinking):
    x, w = PANEL_X, PANEL_WIDTH
    # title
    screen.blit(MINI_IMAGES['wN'], (x, BOARD_Y + 2))
    title = FONTS['title'].render("Python Chess", True, TEXT)
    screen.blit(title, (x + 30, BOARD_Y))

    cardH = 58
    blackCard = p.Rect(x, BOARD_Y + 40, w, cardH)
    footerY = BOARD_Y + BOARD_HEIGHT - 16
    whiteCard = p.Rect(x, footerY - 12 - cardH, w, cardH)
    logRect = p.Rect(x, blackCard.bottom + 10, w, whiteCard.top - 10 - blackCard.bottom - 10)

    drawPlayerCard(screen, gs, blackCard, 'b', AIThinking)
    drawMoveLog(screen, gs, logRect)
    drawPlayerCard(screen, gs, whiteCard, 'w', AIThinking)

    # key hints
    hx = x
    for key, action in (("Z", "undo"), ("R", "new game")):
        keyLabel = FONTS['small'].render(key, True, TEXT)
        keyRect = p.Rect(hx, footerY - 2, keyLabel.get_width() + 12, 20)
        p.draw.rect(screen, PANEL_ACTIVE, keyRect, border_radius=5)
        screen.blit(keyLabel, keyLabel.get_rect(center=keyRect.center))
        actionLabel = FONTS['small'].render(action, True, TEXT_MUTED)
        screen.blit(actionLabel, (keyRect.right + 6, footerY + 1))
        hx = keyRect.right + 6 + actionLabel.get_width() + 18


# ---------------------------------------------------------------- animation & overlays

def animateMove(move, screen, gs, clock):
    """Slide the moved piece from its start square to its end square with an ease-out curve."""
    dR = move.endRow - move.startRow
    dC = move.endCol - move.startCol
    frameCount = int(10 + 3 * math.hypot(dR, dC))
    start = squareRect(move.startRow, move.startCol)
    end = squareRect(move.endRow, move.endCol)
    for frame in range(frameCount + 1):
        t = frame / frameCount
        t = 1 - (1 - t) ** 3  # ease-out cubic
        drawGameState(screen, gs, [], (), hidden=(move.endRow, move.endCol))
        # draw captured piece where it stood until the mover arrives
        if move.pieceCaptured != '--' and t < CAPTURE_HIDE_AT:
            capRow = move.endRow
            if move.enPassant:
                capRow = move.endRow + 1 if move.pieceCaptured[0] == 'b' else move.endRow - 1
            capRect = squareRect(capRow, move.endCol)
            drawPiece(screen, move.pieceCaptured, capRect.x, capRect.y)
        x = start.x + (end.x - start.x) * t
        y = start.y + (end.y - start.y) * t
        drawPiece(screen, move.pieceMoved, int(x), int(y))
        p.display.flip()
        clock.tick(60)


def drawEndGameText(screen, title, subtitle):
    shade = p.Surface((BOARD_WIDTH, BOARD_HEIGHT), p.SRCALPHA)
    shade.fill((10, 12, 16, 150))
    screen.blit(shade, (BOARD_X, BOARD_Y))

    card = p.Rect(0, 0, 300, 150)
    card.center = (BOARD_X + BOARD_WIDTH // 2, BOARD_Y + BOARD_HEIGHT // 2)
    p.draw.rect(screen, (10, 11, 14), card.move(0, 6), border_radius=16)
    p.draw.rect(screen, PANEL, card, border_radius=16)
    p.draw.rect(screen, ACCENT, p.Rect(card.x + 120, card.y, 60, 4), border_radius=2)

    t = FONTS['big'].render(title, True, TEXT)
    screen.blit(t, t.get_rect(center=(card.centerx, card.y + 48)))
    s = FONTS['name'].render(subtitle, True, ACCENT)
    screen.blit(s, s.get_rect(center=(card.centerx, card.y + 88)))
    h = FONTS['small'].render("Press R to play again", True, TEXT_MUTED)
    screen.blit(h, h.get_rect(center=(card.centerx, card.y + 120)))


if __name__ == "__main__":
    main()
