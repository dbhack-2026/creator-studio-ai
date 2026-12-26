import unittest
from PIL import Image, ImageDraw, ImageChops, ImageStat
from creator_studio.edge_composite import VERSION, matte
from creator_studio.environment_motion import EnvironmentLayer
from creator_studio.image_motion import validate_motion

class EdgeCompositeTests(unittest.TestCase):
    def test_mask_boundary_and_core(self):
        hard=Image.new("L",(360,640))
        ImageDraw.Draw(hard).polygon([(62,160),(290,195),(275,420),(70,388)],fill=255)
        new,bounds=matte(hard,kind="environment")
        old,_=matte(hard,kind="environment",legacy_radius=2.16,mode="legacy")
        support=hard.crop(bounds)
        from PIL import ImageFilter
        rim=ImageChops.subtract(support,support.filter(ImageFilter.MinFilter(3)))
        # Also include a crop-padding aware rectangular boundary test below.
        self.assertEqual(ImageChops.multiply(new,rim).getextrema()[1],0)
        self.assertGreater(ImageChops.multiply(old,rim).getextrema()[1],0)
        self.assertEqual(new.getextrema()[1],255)
        self.assertEqual(ImageChops.multiply(new,ImageChops.invert(support)).getextrema()[1],0)
        self.assertGreater(ImageStat.Stat(new).mean[0],ImageStat.Stat(old).mean[0]*.72)

    def test_rectangle_and_narrow_stream_feather(self):
        for width in (10,40,180):
            hard=Image.new("L",(360,640))
            ImageDraw.Draw(hard).rectangle((80,100,80+width,350),fill=255)
            mask,_=matte(hard,kind="state")
            self.assertEqual(mask.getpixel((0,100)),0)
            self.assertEqual(mask.getpixel((width//2,100)),255)
            row=[mask.getpixel((x,100)) for x in range(width//2+1)]
            self.assertEqual(row,sorted(row))

    def test_motion_boundary_static_but_core_active(self):
        base=Image.new("RGB",(360,640),(25,60,90))
        draw=ImageDraw.Draw(base)
        for x in range(72,289,7): draw.line((x,160,x+4,385),fill=(95,205,222),width=3)
        effect={"kind":"advected_water","polygon":[[.2,.25],[.8,.25],[.8,.6],[.2,.6]],"direction":[1,.2],"speed":1.2,"strength":1}
        a,b=base.copy(),base.copy()
        layer=EnvironmentLayer(base,effect)
        layer.apply(a,.15);layer.apply(b,1.2)
        self.assertEqual(a.crop((72,160,289,161)).tobytes(),base.crop((72,160,289,161)).tobytes())
        self.assertIsNotNone(ImageChops.difference(a.crop((100,190,260,350)),b.crop((100,190,260,350))).getbbox())

    def test_directional_flow_mode_identity(self):
        m={"effect":"directional_flow","polygon":[[.2,.25],[.8,.25],[.8,.6],[.2,.6]],"direction":[1,0],"focus":[.5,.5],"zoom":1.5,"cut_fraction":.5}
        self.assertEqual(validate_motion(m)["edge_blend"],VERSION)
        self.assertNotEqual(validate_motion(m),validate_motion({**m,"edge_blend":"legacy"}))
        with self.assertRaises(ValueError):validate_motion({**m,"edge_blend":"unknown"})
