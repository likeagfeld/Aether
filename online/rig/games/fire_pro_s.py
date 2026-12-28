"""Fire Pro Wrestling S on the rig."""

GAMES = {
    "fps": dict(dir="fire-pro-s", hook_base=0x06002E40, mailbox=0x06003FF8, boot=(), mk="mkfps.py", mb="_mb",
                save=0x002FC000),      # mb: the hook's own symbol, in its bss
}

# Fire Pro Wrestling S: the rand state and the frame counter, which the wire's hash covers (--logic on more: FPS_LOGIC).
FPS_LOGIC = ((0x06056250, 0x06056254), (0x0605E538, 0x0605E53C))
LOGIC = {"fps": (FPS_LOGIC, ())}
