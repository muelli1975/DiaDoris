"""Verify stereo sample order, seeking, silence and the device clock."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from diadoris.audio import RATE
from diadoris.playback import Playback


class PlaybackTest(unittest.TestCase):
    def test_device_callback_and_clock(self):
        timing = SimpleNamespace(outputBufferDacTime=3.0)
        source = np.array([[11, -11], [22, -22], [33, -33]], dtype='<i2')
        with tempfile.TemporaryDirectory() as folder, patch('sounddevice.OutputStream') as output:
            path = Path(folder) / 'test.s16'
            source.tofile(path)
            player = Playback(path, 1 / RATE)
            try:
                samples = np.empty((4, 2), dtype='<i2')
                output.call_args.kwargs['callback'](samples, 4, timing, None)
                np.testing.assert_array_equal(samples, [[22, -22], [33, -33], [0, 0], [0, 0]])
                output.return_value.time = 3.125
                self.assertAlmostEqual(player.elapsed(), .125)
            finally:
                player.close()
            output.return_value.close.assert_called_once()
