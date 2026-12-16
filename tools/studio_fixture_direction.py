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
