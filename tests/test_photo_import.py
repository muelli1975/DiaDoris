"""Exercise the actual photo entry point and reject accidental animation flattening."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]
from diadoris.model import Project
from diadoris.render import Renderer


def render_photo(path):
    project = Project()
    return Renderer(project).pair(project.add_resource(path).id)[0]


class PhotoImportTests(unittest.TestCase):
    def test_full_sbs_keeps_outer_columns(self):
        with TemporaryDirectory() as d:
            for width in (512, 513, 515):
                path = Path(d) / 'sample_sbs.png'
                half = width // 2
                photo = Image.new('RGBA', (width, 16), 'green')
                photo.paste('red', (0, 0, half, 16))
                photo.paste('blue', (width-half, 0, width, 16))
                photo.putpixel((width-1, 0), (23, 45, 67, 117))
                photo.save(path)
                original_bytes = path.read_bytes()
                project = Project()
                resource = project.add_resource(path)
                left, right = Renderer(project).pair(resource.id)
                self.assertEqual(left.tobytes(), photo.crop((0, 0, half, 16)).tobytes())
                self.assertEqual(right.tobytes(), photo.crop((width-half, 0, width, 16)).tobytes())
                resource.layout = 'half_sbs'
                if width % 2:
                    with self.assertRaises(ValueError):
                        Renderer(project).pair(resource.id)
                self.assertEqual(path.read_bytes(), original_bytes)

    def test_still_and_animation(self):
        with TemporaryDirectory() as d:
            folder = Path(d).resolve()
            path = folder / 'test_sbs.AVIF'
            photo = Image.new('RGB', (32, 16), (40, 50, 180))
            photo.save(path, quality=60, subsampling='4:4:4')
            self.assertTrue("*.avif" in (ROOT / "src/diadoris/app.py").read_text(encoding="utf-8"))
            result = render_photo(path)
            size = result.size if isinstance(result, Image.Image) else result.shape[1::-1]
            self.assertEqual(size, (16, 16))
            photo.save(path, save_all=True, duration=[33, 34],
                       append_images=[Image.new('RGB', photo.size, 'red')])
            with self.assertRaises((ValueError, RuntimeError)):
                render_photo(path)


if __name__ == '__main__':
    unittest.main()
