import unittest

import cut


def edl(shots=10, seconds=6.0):
    items = [{'id': 's%d' % index, 'key': 'shot_%02d' % index, 'src': 'img%02d.png' % index,
              'start': (index - 1) * seconds, 'end': index * seconds,
              'zoom': 1.15, 'fx': 0.5, 'fy': 0.42, 'trans': 'cut', 'move': 'still', 'grade': 'warm', 'note': ''}
             for index in range(1, shots + 1)]
    words = [{'t': round(0.2 + index * 0.55, 2), 'e': round(0.5 + index * 0.55, 2), 'w': 'word%d' % index}
             for index in range(int(shots * seconds * 1.7))]
    return {'shots': items, 'dur': shots * seconds, 'cap': {'words': words},
            'lumo': {'on': False, 'cues': []}, 'hand': {'cues': []}, 'ov': [], 'sfx': [], 'dir': {'notes_fa': []}}


def context(shots, seconds):
    beats = [{'line': ' '.join('word%d' % index for index in range(line * 10, line * 10 + 10)),
              'beat_type': 'setup', 'needs': ''} for line in range(shots)]
    return {'fmt': 'short', 'beats': beats, 'board': [], 'res': {'production': {'version': 1}},
            'script': ' '.join(beat['line'] for beat in beats), 'opts': {}}


class EditRhythmTest(unittest.TestCase):
    def test_cut_in_on_the_same_picture_keeps_the_reference_rhythm(self):
        board = edl()
        cut._split_long(board, 4.0)
        self.assertGreaterEqual(len(board['shots']), 15)
        self.assertEqual(len({shot['src'] for shot in board['shots']}), 10)
        self.assertTrue(all(shot['end'] - shot['start'] <= 4.0 for shot in board['shots']))
        shots = sorted(board['shots'], key=lambda shot: shot['start'])
        self.assertEqual(shots[0]['start'], 0)
        self.assertEqual(shots[-1]['end'], 60.0)
        self.assertGreater(len({shot['zoom'] for shot in shots}), 1)

    def test_a_directed_storyboard_still_gets_the_cut_rhythm(self):
        board = edl()
        cut.offline_direct(board, context(10, 6.0), {})
        self.assertGreaterEqual(len(board['shots']), 15)
        self.assertEqual(len({shot['src'] for shot in board['shots']}), 10,
                         'the extra cuts must reuse the storyboard pictures, not add new ones')
        # 1.7: the default profile is Pinicore (a cut roughly every 2 s), so a 6 s shot becomes 1.5 s pieces
        self.assertEqual(sorted({round(shot['end'] - shot['start'], 2) for shot in board['shots']}), [1.5])

    def test_the_mack_profile_holds_longer(self):
        cut.X['cfg'] = lambda: {'cut_profile': 'mack'}
        try:
            board = edl()
            cut.offline_direct(board, context(10, 6.0), {})
            self.assertEqual(sorted({round(shot['end'] - shot['start'], 2) for shot in board['shots']}), [3.0])
        finally:
            cut.X.pop('cfg', None)

    def test_a_locked_shot_is_left_alone(self):
        board = edl(shots=1, seconds=9.0)
        board['shots'][0]['lock'] = True
        cut._split_long(board, 4.0)
        self.assertEqual(len(board['shots']), 1)


if __name__ == '__main__':
    unittest.main()
