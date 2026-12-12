idf_component_register(
    SRCS "app_main.c" "synth.c" "midi_file.c" "player.c" "songs.c" "ui.c" "settings.c" "screenshot.c"
    INCLUDE_DIRS "."
    EMBED_FILES
        "midi/fur_elise.mid"
        "midi/twinkle.mid"
        "midi/ode_to_joy.mid"
        "midi/brahms_lullaby.mid"
        "midi/minuet_in_g.mid"
        "midi/gymnopedie_1.mid"
        "midi/moonlight.mid"
        "midi/gnossienne_1.mid"
)
target_compile_options(${COMPONENT_LIB} PRIVATE -O2 -ffast-math)
