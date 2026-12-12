"""Original geometric landscapes with synthetic landmark metadata."""

from PIL import Image, ImageDraw, TiffImagePlugin

PLACES = {
    "paris": (48.8584, 2.2945),
    "warsaw": (52.2478, 21.0142),
    "london": (51.5007, -0.1246),
}


def dms(number):
    seconds = round(abs(number) * 3600 * 100)
    return (
        seconds // 360000,
        seconds // 6000 % 60,
        TiffImagePlugin.IFDRational(seconds % 6000, 100),
    )


def draw_photo(file, place="paris", orientation=1):
    lat, lon = PLACES[place]
    image = Image.new("RGB", (720, 480), "#efb998")
    pen = ImageDraw.Draw(image)
    x = 170 + list(PLACES).index(place) * 180
    pen.ellipse((x - 70, 55, x + 70, 195), fill="#ffeac1")
    pen.polygon(
        [
            (0, 285),
            (175, 125),
            (350, 240),
            (540, 138),
            (720, 260),
            (720, 480),
            (0, 480),
        ],
        fill="#647b7a",
    )
    pen.polygon(
        [(0, 205), (320, 355), (720, 225), (720, 480), (0, 480)], fill="#214846"
    )
    exif = Image.Exif()
    exif[274] = orientation
    exif[34665] = {36867: "2025:05:17 12:00:00"}
    exif[34853] = {
        1: "N" if lat >= 0 else "S",
        2: dms(lat),
        3: "E" if lon >= 0 else "W",
        4: dms(lon),
    }
    image.save(file, "JPEG", exif=exif)
