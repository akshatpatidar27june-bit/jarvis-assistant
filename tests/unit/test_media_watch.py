from shilex.app.media_watch import PLAYING_AFTER_S, MediaWatch
from shilex.core.events import EventBus


def test_short_sounds_are_not_music_but_songs_are():
    bus = EventBus()
    changes = []
    bus.subscribe(lambda e: changes.append(e.payload.playing), types={"media.playback"})
    watch = MediaWatch(bus, None)
    # A 3-second notification sound (2026-10-11 09:51:57) must not count.
    for t in (0.0, 1.5, 3.0):
        watch.observe(True, t)
    watch.observe(False, 4.5)
    assert watch.playing is False and changes == []
    # A song that keeps playing does.
    for t in (10.0, 11.5, 13.0, 14.5):
        watch.observe(True, t)
    assert watch.playing is True and changes == [True]
    # One silent poll between tracks isn't a stop; two are.
    watch.observe(False, 16.0)
    assert watch.playing is True
    watch.observe(True, 17.5)
    watch.observe(False, 19.0)
    watch.observe(False, 20.5)
    assert watch.playing is False and changes == [True, False]
    assert PLAYING_AFTER_S >= 4.0
