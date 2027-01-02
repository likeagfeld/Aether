def _room_game(title, game=0):
    key = ROOM_GAME_IDS.get(game)
    if key:
        return next(g for g in ROOM_GAMES if g[0] == key)
    t = (title or "").upper()
    return next((g for g in ROOM_GAMES if g[0] in t and g[0] not in ROOM_ID_ONLY), None)


def game_seats(title, game=0):
    """(seats, kind, bytes per pad, lockstep delay) for a game, by its match id, else by its title."""
    g = _room_game(title, game)
    if g is None:
        return 2, K_RELAY, 1, 0
    key, seats, kind, pad, delay = g
    return ROOM_ID_SEATS.get(game, seats), kind, ROOM_ID_PAD.get(game, pad), ROOM_FIXED_DELAY.get(key, delay)


def game_stick(game):
    """Is the lower half of this game's pads a 3D pad's stick (or a wheel and pedals)?"""
    g = _room_game(None, game)
    return g is not None and game_seats(None, game)[2] == 4 and g[0] not in ROOM_NO_STICK


def game_members(title, game=0):
    """The most people, watchers too, in a room with this game (or with none)."""
    g = _room_game(title, game)
    return ROOM_GAME_MEMBERS.get(g[0], ROOM_MEMBERS) if g else ROOM_MEMBERS


def seats_known(title, game):
    """game_seats is this game's, not its default: a newer host may play a game we do not know with more seats."""
    return _room_game(title, game) is not None or game in RELAY_GAME_IDS


def no_game_delay():
    """--no-game-delay (the default): every game's delay is the room's delay mode's, Winter Heat's too."""
    ROOM_FIXED_DELAY.clear()


def game_delay():
    """--game-delay: the games in GAME_FIXED_DELAY keep their own delay whatever the room's mode."""
    ROOM_FIXED_DELAY.update(GAME_FIXED_DELAY)
    log.warning("--game-delay: %s keep a fixed input delay", ", ".join(
        "%s %d" % kv for kv in sorted(GAME_FIXED_DELAY.items())))


def game_fixed_delay(title, game=0):
    """The input delay this game always plays at, or None: the room's delay mode decides."""
    g = _room_game(title, game)
    return ROOM_FIXED_DELAY.get(g[0]) if g else None


