"""The date on which the disk image says it was made, from the name of its window's picture.

With the same picture it is the same, so that the same input gives the same bytes. With another one
it differs, so that the Finder cannot mix the two disks up. See art/build.py.
"""
YEAR_2001, TEN_YEARS = 3061152000, 315360000  # in seconds, the first one since 1904


def of(name):
    assert name.startswith("window-") and name.endswith(".tiff"), name
    return YEAR_2001 + int(name[7:15], 16) % TEN_YEARS
