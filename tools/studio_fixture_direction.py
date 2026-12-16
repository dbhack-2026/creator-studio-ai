"""Subject-specific camera direction for the electronics acceptance fixture."""
BOARD_CAMERA_PATH = (
    (0.0, (3,-4,4), (0,0,.55), 58),
    (0.5, (2.5,-4.3,3.7), (0,0,.55), 58),
    (1.0, (1.8,-4.5,3.4), (0,0,.55), 58),
)

# Acceptance-fixture choreography only. Angles in radians, offsets in scene units.
GLASSES_REVEAL = (
    (0., (0., 0., 0.), (0., 0., -.50)),
    (.5, (0., 0., 0.), (0., .08, 0.)),
    (1., (0., 0., 0.), (0., 0., .50)),
)
CHIP_ASSEMBLY = (
    (0., (0., 0., .65), (0., 0., -.45)),
    (.55, (0., 0., .27), (0., 0., -.15)),
    (1., (0., 0., 0.), (0., 0., 0.)),
)
PHONE_REVEAL = (
    (0., (0., 0., 0.), (0., 0., -.55)),
    (.5, (0., 0., 0.), (0., -.08, 0.)),
    (1., (0., 0., 0.), (0., 0., .55)),
)


# A lens element travels along the optical axis into its housing. The camera
# remains fixed; this is an assembly cutaway, not a simulated camera zoom.
LENS_ASSEMBLY = (
    (0., (0., -.90, 0.), (0., 0., 0.)),
    (.5, (0., -.48, 0.), (0., 0., 0.)),
    (1., (0., 0., 0.), (0., 0., 0.)),
)

# Authored asset identities and subjects; timing comes from the current script.
MOTION_ASSETS = {"original:studio-composition-0": "smart glasses",
                 "original:studio-composition-2": "camera lens",
                 "original:studio-composition-4": "printed circuit board",
                 "original:studio-composition-6": "mobile phone"}

# Longer assembly: align the element with the optical axis, then seat it.
# The fixed housing provides visual context throughout the action.
LENS_ALIGN_AND_SEAT = (
    (0., (-.35, -1.25, .35), (0., .18, -.10)),
    (.38, (0., -.95, 0.), (0., 0., 0.)),
    (.72, (0., -.42, 0.), (0., 0., 0.)),
    (1., (0., 0., 0.), (0., 0., 0.)),
)
