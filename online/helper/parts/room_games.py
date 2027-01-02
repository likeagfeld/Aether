K_RELAY, K_LOCKSTEP = 1, 2
# seats by title (any title containing the key); every other game: two seats through the relay
ROOM_GAMES = (("SATURN BOMBERMAN", 10, K_LOCKSTEP, 1, 6), ("GUARDIAN HEROES", 6, K_LOCKSTEP, 2, 6),
              ("FIGHTERS MEGAMIX", 2, K_LOCKSTEP, 2, 6), ("DIE HARD ARCADE", 2, K_LOCKSTEP, 2, 6),
              ("DEATH TANK ZWEI", 7, K_LOCKSTEP, 2, 6), ("WINTER HEAT", 4, K_LOCKSTEP, 2, 6),
              ("FIGHTING VIPERS", 2, K_LOCKSTEP, 2, 6), ("VIRTUA FIGHTER 2", 2, K_LOCKSTEP, 2, 6),
              ("KERIOTOSSE", 4, K_LOCKSTEP, 2, 6),
              ("WARCRAFT II", 2, K_LOCKSTEP, LS_TRANSPORT, 6),   # a transport slot, not a pad
              ("GUNGRIFFON II 2P", 2, K_LOCKSTEP, 2, 6),  # Aether's; G5's own title is the relay disc
              ("THREE DIRTY DWARVES", 3, K_LOCKSTEP, 2, 6),
              ("RADIANT SILVERGUN", 2, K_LOCKSTEP, 2, 6),
              ("BATSUGUN", 2, K_LOCKSTEP, 2, 6), ("BATTLE GAREGGA", 2, K_LOCKSTEP, 2, 6),
              ("GUARDIAN FORCE", 2, K_LOCKSTEP, 2, 6),
              ("DODONPACHI", 2, K_LOCKSTEP, 2, 6),
              ("FIRE PRO WRESTLING S", 6, K_LOCKSTEP, 2, 6),  # the six-player tap, one player per console
              ("THE LEGEND OF OASIS", 2, K_LOCKSTEP, 2, 6),
              ("CHO ANIKI", 2, K_LOCKSTEP, 2, 6),
              ("COTTON BOOMERANG", 2, K_LOCKSTEP, 2, 6),
              ("STREET FIGHTER ALPHA", 2, K_LOCKSTEP, 2, 6),
              ("BLAST CHAMBER", 4, K_LOCKSTEP, 2, 6),  # the four-player tap, one player per console
              ("DECATHLETE", 2, K_LOCKSTEP, 2, 6),
              ("SEGA RALLY CHAMP. PLUS", 4, K_LOCKSTEP, 4, 6),    # the button word, then a 3D pad's wheel and pedals
              ("DAYTONA USA CE", 2, K_LOCKSTEP, 4, 6),
              ("VIRTUAL-ON", 2, K_LOCKSTEP, 2, 6),
              ("PUZZLE BOBBLE 3", 2, K_LOCKSTEP, 2, 6),
              ("VIRTUA FIGHTER REMIX", 2, K_LOCKSTEP, 2, 6),
              ("PUYO PUYO SUN", 2, K_LOCKSTEP, 2, 6),
              ("SEGA WORLDWIDE SOCCER 98", 4, K_LOCKSTEP, 2, 6),
              ("SHADOWS OF THE TUSK", 2, K_LOCKSTEP, 2, 6),
              ("BURNING RANGERS", 2, K_LOCKSTEP, 2, 6),  # co-op and Versus, one player per console
              ("SONIC R", 5, K_LOCKSTEP, 2, 6),
              ("NIGHTS INTO DREAMS", 2, K_LOCKSTEP, 4, 6),
              ("MANX TT SUPERBIKE", 2, K_LOCKSTEP, 4, 6),
              ("STREET RACER EXTRA", 8, K_LOCKSTEP, 2, 6),    # one player per console, each with a full screen
              ("VIRTUA RACING", 2, K_LOCKSTEP, 4, 6),
              ("SUPER PUZZLE FIGHTER II", 2, K_LOCKSTEP, 2, 6),
              ("SEXY PARODIUS", 2, K_LOCKSTEP, 2, 6),
              ("SALAMANDER DELUXE PACK", 2, K_LOCKSTEP, 2, 6),
              ("ELEVATOR ACTION RETURNS", 2, K_LOCKSTEP, 2, 6),
              ("X-MEN VS STREET FIGHTER", 2, K_LOCKSTEP, 2, 6),   # with the 4 MB RAM cartridge
              ("DUKE NUKEM 3D", 2, K_LOCKSTEP, 4, 6),     # the pad, then the rest of the game's own packet
              ("ASTAL", 2, K_LOCKSTEP, 2, 6))  # the second player flies the bird
ROOM_NO_STICK = ("DUKE NUKEM 3D",)         # four bytes a pad, but the lower two are no stick
# input delay a game always plays at from its first frame, whatever the room's mode (games.json fixed_delay)
# what a game needs beside its disc (games.json "needs"): "ram4", the 4 MB RAM cartridge
ROOM_NEEDS = {"X-MEN VS STREET FIGHTER": "ram4"}
# the delay choice a room starts a game with; every other game: Adaptive. Winter Heat and DecAthlete need that one for the
# player whose turn it is (OwnTurn), WarCraft II's pads are its own protocol
ROOM_DEFAULT_DELAY = {"SEGA RALLY CHAMP. PLUS": DM_EDGE}
GAME_FIXED_DELAY = {"WINTER HEAT": 7}       # --game-delay: these games keep this delay whatever the room's mode
ROOM_FIXED_DELAY = {}
ROOM_GAME_MEMBERS = {"WARCRAFT II": 12}     # its pads are 12 bytes: a small helper has no memory for more of them
# the lockstep discs by match id (games.json; test_manifest keeps them equal)
ROOM_GAME_IDS = {0x20EB4DDD: "SATURN BOMBERMAN", 0xE7558C56: "GUARDIAN HEROES", 0x99C1ECA1: "FIGHTERS MEGAMIX",
                 0xFE60B651: "DIE HARD ARCADE", 0xF3088D4F: "DEATH TANK ZWEI", 0x5AD43FB7: "WINTER HEAT",
                 0x06AAC79E: "WINTER HEAT",
                 0xC1D6678E: "KERIOTOSSE", 0x0B92CDD7: "WARCRAFT II",
                 0x402C9A54: "BATSUGUN", 0x3E7A892F: "BATTLE GAREGGA",
                 0x0630E1E1: "GUARDIAN FORCE",
                 0xA278D664: "DODONPACHI",
                 0x0C542E8C: "FIGHTING VIPERS", 0x6D6A0788: "VIRTUA FIGHTER 2", 0xD9B290D9: "RADIANT SILVERGUN",
                 0x427EBFAF: "FIRE PRO WRESTLING S", 0x9CC23CB8: "THREE DIRTY DWARVES",
                 0xE4225CD8: "THE LEGEND OF OASIS",
                 0x11659EE9: "CHO ANIKI", 0x1CD04323: "COTTON BOOMERANG", 0xE074E35A: "STREET FIGHTER ALPHA", 0x3444CE4A: "BLAST CHAMBER",
                 0xF1B4D0BA: "BURNING RANGERS", 0x9CD26307: "BURNING RANGERS",
                 0xD3F6BC28: "BURNING RANGERS", 0x91E8401E: "BURNING RANGERS",
                 # our own boot chain's discs (the ids above stay for the copies made before)
                 0x5BF4342C: "SATURN BOMBERMAN", 0xDADF336C: "GUARDIAN HEROES", 0x7F0954BB: "FIGHTERS MEGAMIX",
                 0xA18DD9A0: "DIE HARD ARCADE", 0x0D4305F8: "DEATH TANK ZWEI", 0x7CF192AF: "WINTER HEAT",
                 0xCBA4B7E8: "KERIOTOSSE", 0x8548D934: "WARCRAFT II", 0x68829BD4: "BATTLE GAREGGA",
                 0x58FBEE40: "GUARDIAN FORCE", 0xC3526ED5: "DODONPACHI", 0xF9E61558: "FIGHTING VIPERS",
                 0x5ADBBDFC: "VIRTUA FIGHTER 2", 0x2F485194: "RADIANT SILVERGUN", 0x80D7C191: "FIRE PRO WRESTLING S",
                 0xA9F6DEF5: "THREE DIRTY DWARVES", 0x6CF78591: "THE LEGEND OF OASIS", 0xB859CF10: "CHO ANIKI",
                 0x69DDBB6B: "COTTON BOOMERANG", 0x771969F1: "STREET FIGHTER ALPHA", 0xC77094DA: "BLAST CHAMBER",
                 0x2269DA27: "BURNING RANGERS",
                 # rebuilt so that no retail file the old-bytes scanner flags is written (the ids above stay listed)
                 0xE788512B: "KERIOTOSSE", 0xF90BDF8B: "THREE DIRTY DWARVES",
                 # the retail disc, its own network mode on LikeAGFeld's glue (no classic build, no retail file written)
                 0x09B28CF7: "WARCRAFT II",
                 # the retail disc, its library neither patched nor loaded
                 0x3C247F6C: "SATURN BOMBERMAN",
                 # v0.6: v0.5's fixes (91E8401E) on our own boot chain (2269DA27)
                 0xFAEFA57E: "BURNING RANGERS",
                 # mkonline.py NEXT_IDS: the shared room program and lsnet.h changed under every game (the ids above stay)
                 0x891AC2A5: "SATURN BOMBERMAN", 0xC3E6AFEA: "GUARDIAN HEROES", 0x39CE2DDA: "FIGHTERS MEGAMIX",
                 0x342BC13B: "DIE HARD ARCADE", 0x038016A5: "DEATH TANK ZWEI", 0xC8377E6E: "WINTER HEAT",
                 0xD02A72D3: "KERIOTOSSE", 0xAA8B266E: "WARCRAFT II", 0xFB60C5EE: "BATTLE GAREGGA",
                 0x3B4B7757: "GUARDIAN FORCE", 0x59DAEF15: "DODONPACHI", 0x3A4F6FA5: "FIGHTING VIPERS",
                 0xD919D43A: "VIRTUA FIGHTER 2", 0x22AE9B9A: "RADIANT SILVERGUN", 0x515AC1B2: "FIRE PRO WRESTLING S",
                 0x743F4586: "THREE DIRTY DWARVES", 0x9E1A2E02: "THREE DIRTY DWARVES", 0x53E27A7C: "THE LEGEND OF OASIS", 0x495F9E49: "CHO ANIKI",
                 0x89005BE5: "COTTON BOOMERANG", 0x651F877C: "STREET FIGHTER ALPHA", 0x36C0EFDC: "BLAST CHAMBER",
                 0x12799C81: "BURNING RANGERS", 0xC0392131: "BURNING RANGERS",
                 # the games whose hook changed after that
                 0x3BA70E21: "SATURN BOMBERMAN", 0xB6B75AE1: "STREET FIGHTER ALPHA",
                 0x0CF41175: "THE LEGEND OF OASIS", 0xE80DA35D: "FIRE PRO WRESTLING S",
                 0x51C94A11: "BLAST CHAMBER",
                 0x300E33BE: "RADIANT SILVERGUN",
                 # both consoles' games stay equal whatever their processors' and drives' timing
                 0xFD74A9D3: "FIGHTERS MEGAMIX", 0x56E4E852: "FIGHTING VIPERS", 0x991AD689: "VIRTUA FIGHTER 2",
                 0x3FCA5FFB: "GUARDIAN HEROES", 0xFB760DF2: "DODONPACHI",
                 0x36E71D08: "SATURN BOMBERMAN", 0x8008874B: "DECATHLETE", 0x057E7EEF: "DECATHLETE",
                 0xF9CEEDE8: "SEGA RALLY CHAMP. PLUS", 0x19DA08F9: "SEGA RALLY CHAMP. PLUS",
                 0x9EE6F8F9: "SEGA RALLY CHAMP. PLUS", 0x4B57DD4E: "SEGA RALLY CHAMP. PLUS", 0x6001E306: "SEGA RALLY CHAMP. PLUS", 0x77759515: "SEGA RALLY CHAMP. PLUS",
                 0x116389BA: "DAYTONA USA CE", 0x9E374B4A: "DAYTONA USA CE",
                 0xAE90C495: "VIRTUAL-ON", 0xE6B04577: "VIRTUAL-ON",
                 0xDF74226B: "BATTLE GAREGGA", 0xF174B014: "BURNING RANGERS",
                 # mkonline.py ADAPTER_IDS: the discs for both modems, not in the feed yet
                 0xA3215DBE: "SATURN BOMBERMAN", 0x1D3B04CE: "COTTON BOOMERANG", 0xA22C6474: "DODONPACHI",
                 0x14478C47: "FIRE PRO WRESTLING S", 0x300C1E27: "BATTLE GAREGGA", 0x14071EF0: "DECATHLETE",
                 0xB2F55A26: "FIGHTING VIPERS", 0x0DD9E9EB: "GUARDIAN FORCE", 0xBA602E22: "RADIANT SILVERGUN",
                 0xC3C07C4B: "CHO ANIKI", 0x72081C65: "DIE HARD ARCADE", 0x07EB393A: "MANX TT SUPERBIKE",
                 0xA4A436D2: "NIGHTS INTO DREAMS", 0xF82EA952: "STREET FIGHTER ALPHA", 0x87D0D60E: "STREET RACER EXTRA",
                 0xCCEC903A: "VIRTUA RACING", 0x3A56EEB9: "SUPER PUZZLE FIGHTER II", 0x7A155013: "SEXY PARODIUS",
                 0x4DBC011E: "SALAMANDER DELUXE PACK", 0x6A53A0C3: "BATSUGUN", 0x5DC721CE: "ELEVATOR ACTION RETURNS",
                 0xD3886429: "BLAST CHAMBER", 0x35D0E4A3: "FIGHTERS MEGAMIX", 0xD00E85D1: "SEGA RALLY CHAMP. PLUS",
                 0xC2596FFE: "VIRTUA FIGHTER 2", 0xFA6315FF: "VIRTUAL-ON", 0x7D2AEB53: "WINTER HEAT",
                 0x1EC6F407: "DEATH TANK ZWEI", 0x44E8334D: "DUKE NUKEM 3D", 0xEFFEF4D1: "ASTAL",
                 0xA20FF819: "BURNING RANGERS", 0xEF512B0B: "BURNING RANGERS", 0xA154E673: "GUARDIAN HEROES", 0xAA3A761B: "KERIOTOSSE",
                 0xF38A5D3D: "THE LEGEND OF OASIS", 0x5C4D407D: "SONIC R", 0x69E5D321: "THREE DIRTY DWARVES",
                 0xBD880F64: "WARCRAFT II", 0x1B967B86: "DAYTONA USA CE", 0x0921374F: "PUYO PUYO SUN", 0x9E8F6AD0: "PUZZLE BOBBLE 3",
                 0x0D846B42: "SHADOWS OF THE TUSK", 0x33922FB6: "VIRTUA FIGHTER REMIX", 0x2F70EA07: "SEGA WORLDWIDE SOCCER 98",
                 # new games, not in the feed yet
                 0x3B09E3F1: "ASTAL", 0xE793BA00: "ASTAL", 0x3155C7D5: "DUKE NUKEM 3D", 0xAF9B9A41: "DUKE NUKEM 3D", 0x97D81060: "SONIC R", 0x824C4DCA: "SONIC R", 0x1A85B79A: "NIGHTS INTO DREAMS", 0xF64DBC6E: "NIGHTS INTO DREAMS", 0x2396A42F: "MANX TT SUPERBIKE", 0x8F7C4442: "MANX TT SUPERBIKE", 0xACC84B4C: "STREET RACER EXTRA", 0xC38E1058: "STREET RACER EXTRA",
                 0x54511DA7: "VIRTUA RACING",
                 0x4E1F8A33: "SUPER PUZZLE FIGHTER II", 0xB6ABF2EA: "X-MEN VS STREET FIGHTER",
                 0x75161DBC: "SEXY PARODIUS",
                 0x97EB05B8: "SALAMANDER DELUXE PACK",
                 0x05BBECC6: "BATSUGUN",
                 0xD1FF0866: "ELEVATOR ACTION RETURNS",
                 0x61B4B7F1: "PUZZLE BOBBLE 3",
                 0x85EC2AEC: "VIRTUA FIGHTER REMIX",
                 0x14EC1AFB: "PUYO PUYO SUN",
                 0x835BB211: "SEGA WORLDWIDE SOCCER 98", 0xC3199A15: "SEGA WORLDWIDE SOCCER 98",
                 0x1FBA7B8E: "SHADOWS OF THE TUSK"}
# a disc whose pads are wider than its title's row (the same title, a later wire): by match id. Burning Rangers' analog
# discs (the button word, then the 3D pad's stick): 9CD26307 (v0.3), D3F6BC28 (v0.4), 91E8401E (v0.5), 2269DA27 (our own
# boot chain), FAEFA57E (v0.6) and 12799C81 and C0392131 (its next two); F1B4D0BA, the disc before them, keeps its row's 2 bytes
ROOM_ID_PAD = {0x9CD26307: 4, 0xD3F6BC28: 4, 0x91E8401E: 4, 0x2269DA27: 4, 0xFAEFA57E: 4, 0x12799C81: 4, 0xC0392131: 4}
ROOM_ID_PAD[0xEF512B0B] = 4             # the same game's disc for both modems
ROOM_ID_PAD.update({0xF174B014: 4, 0xA20FF819: 4})    # both again: player 2 comes up beside player 1 at a mission's start
# discs made before their game took more players: Worldwide Soccer 98's, Sega Rally's
ROOM_ID_SEATS = {0x835BB211: 2, 0x19DA08F9: 2, 0x9EE6F8F9: 2, 0x4B57DD4E: 2, 0xF9CEEDE8: 2}
# titles a relay disc also carries (the classic builds'): these games are known by their match id alone
ROOM_ID_ONLY = ("DIE HARD ARCADE", "WINTER HEAT", "KERIOTOSSE", "WARCRAFT II", "THREE DIRTY DWARVES", "DECATHLETE",
                "SEGA RALLY CHAMP. PLUS", "DAYTONA USA CE", "VIRTUAL-ON", "PUZZLE BOBBLE 3", "VIRTUA FIGHTER REMIX", "PUYO PUYO SUN", "SEGA WORLDWIDE SOCCER 98", "SHADOWS OF THE TUSK")
# the relay discs by match id (games.json's and the retired ones; test_manifest compares): two seats each
RELAY_GAME_IDS = (0xEFE3800B, 0x3E91E365, 0xF32C55BD, 0xA456ABB8, 0x708F32FA, 0xF78CFE65, 0x267FF9B3, 0x1A0BE2FF,
                  0x871472C4)
# the room programs of each rebuilt game, oldest first: (its two disc checksums, the room program's id, newest / fine /
# retired, the game's version, the room program's). Written by online/tools/mkrooms.py from the feed, never by hand.
ROOM_PROGRAMS = {
    0x07EB393A: ((0x38B0104C, 0x536A1C06, 0x574A356C, "newest", "v0.1", "1.2"),),
    0x0DD9E9EB: ((0x10B1416E, 0x54779662, 0x574A356C, "newest", "v0.12", "1.2"),),
    0x14071EF0: ((0x1FA261BA, 0x73293D97, 0x574A356C, "newest", "v0.11", "1.2"),),
    0x14478C47: ((0x42866A15, 0x4837A322, 0x574A356C, "newest", "v0.12", "1.2"),),
    0x1D3B04CE: ((0x9810598F, 0xE0F38E7F, 0x574A356C, "newest", "v0.11", "1.2"),),
    0x1EC6F407: ((0x9E449D24, 0xDDC4D0CA, 0x574A356C, "newest", "v0.15", "1.2"),),
    0x300C1E27: ((0x8239523F, 0x8B93E665, 0x574A356C, "newest", "v0.14", "1.2"),),
    0x35D0E4A3: ((0x9228CB3E, 0xD4630691, 0x574A356C, "newest", "v0.15", "1.2"),),
    0x3A56EEB9: ((0x6FFCE6C3, 0x891B1B39, 0x574A356C, "newest", "v0.1", "1.2"),),
    0x44E8334D: ((0xEFCEC04A, 0x50EA4903, 0x574A356C, "newest", "v0.1", "1.2"),),
    0x4DBC011E: ((0xF896B77B, 0x531B7BBF, 0x574A356C, "newest", "v0.1", "1.2"),),
    0x5C4D407D: ((0x3C3BF4B5, 0x40DADBBB, 0x574A356C, "newest", "v0.1", "1.2"),),
    0x5DC721CE: ((0xEEE764AF, 0x269A8F0C, 0x574A356C, "newest", "v0.1", "1.2"),),
    0x69E5D321: ((0xC364B60D, 0xB39B747A, 0x574A356C, "newest", "v0.14", "1.2"),),
    0x6A53A0C3: ((0x9CC14CB9, 0x3BAE77EA, 0x574A356C, "newest", "v0.1", "1.2"),),
    0x72081C65: ((0xE81637E4, 0xC44AB8C6, 0x574A356C, "newest", "v0.15", "1.2"),),
    0x7A155013: ((0xF68CA4FA, 0x5D01683E, 0x574A356C, "newest", "v0.1", "1.2"),),
    0x7D2AEB53: ((0x88B108A2, 0xE43A548F, 0x574A356C, "newest", "v0.15", "1.2"),),
    0x87D0D60E: ((0xEE8A7E37, 0x9E75BC40, 0x574A356C, "newest", "v0.1", "1.2"),),
    0xA154E673: ((0x958B8041, 0x7C079CD6, 0x574A356C, "newest", "v0.16", "1.2"),),
    0xA20FF819: ((0xDE8EE7EE, 0x8B701004, 0x574A356C, "newest", "v0.11", "1.2"),),
    0xA22C6474: ((0xC13314D4, 0xBE2EABDB, 0x574A356C, "newest", "v0.13", "1.2"),),
    0xA3215DBE: ((0x2AD82594, 0xA1C1C07A, 0x574A356C, "newest", "v0.24", "1.2"),),
    0xA4A436D2: ((0x097E14F0, 0xA7D4D176, 0x574A356C, "newest", "v0.1", "1.2"),),
    0xAA3A761B: ((0xC9BC0B9F, 0xEC9167AC, 0x574A356C, "newest", "v0.15", "1.2"),),
    0xB2F55A26: ((0xC70BD86D, 0x814015C2, 0x574A356C, "newest", "v0.14", "1.2"),),
    0xBA602E22: ((0x7A166907, 0x2612BD7F, 0x574A356C, "newest", "v0.16", "1.2"),),
    0xBD880F64: ((0x57894E58, 0x948871CA, 0x574A356C, "newest", "v0.13", "1.2"),),
    0xC2596FFE: ((0xD4E718D8, 0x92ACD577, 0x574A356C, "newest", "v0.13", "1.2"),),
    0xC3C07C4B: ((0x9B72B7AC, 0xA990492D, 0x574A356C, "newest", "v0.11", "1.2"),),
    0xCCEC903A: ((0xADCFEA74, 0x0A2DBC31, 0x574A356C, "newest", "v0.1", "1.2"),),
    0xD00E85D1: ((0x437A6772, 0x2FF13B5F, 0x574A356C, "newest", "v0.12", "1.2"),),
    0xD3886429: ((0x77EB26A8, 0x332DF1A4, 0x574A356C, "newest", "v0.5", "1.2"),),
    0xEFFEF4D1: ((0x0459C775, 0x44F6BEDF, 0x574A356C, "newest", "v0.1", "1.2"),),
    0xF38A5D3D: ((0xBAA9851F, 0x141A0F0C, 0x574A356C, "newest", "v0.13", "1.2"),),
    0xF82EA952: ((0xEE022487, 0x9EFDE6F0, 0x574A356C, "newest", "v0.11", "1.2"),),
    0xFA6315FF: ((0x7A1A0E77, 0xD02C9B65, 0x574A356C, "newest", "v0.13", "1.2"),),
}
