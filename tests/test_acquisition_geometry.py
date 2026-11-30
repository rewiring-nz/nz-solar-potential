"""Role-specific building acquisition footprint tests."""

import unittest

import config
from src.acquisition_geometry import buffered_footprints, footprints_by_role
from src.raster_source_selection import survey_requests


class AcquisitionGeometryTests(unittest.TestCase):
    def setUp(self):
        self.outlines = {
            "type": "FeatureCollection",
            "features": [
                {"type": "Feature", "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[1_268_000, 5_007_000], [1_268_010, 5_007_000],
                                     [1_268_010, 5_007_010], [1_268_000, 5_007_010],
                                     [1_268_000, 5_007_000]]],
                }},
                {"type": "Feature", "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[1_268_200, 5_007_000], [1_268_210, 5_007_000],
                                     [1_268_210, 5_007_010], [1_268_200, 5_007_010],
                                     [1_268_200, 5_007_000]]],
                }},
            ],
        }

    def test_buffers_merge_only_at_the_role_that_needs_the_wider_context(self):
        imagery = buffered_footprints(self.outlines, config.ACQUISITION_BUFFER_M["imagery"])
        dsm = buffered_footprints(self.outlines, config.ACQUISITION_BUFFER_M["dsm"])
        self.assertEqual(len(imagery), 2)
        self.assertEqual(len(dsm), 1)

    def test_all_transfer_roles_have_configured_footprints(self):
        footprints = footprints_by_role(self.outlines)
        self.assertEqual(set(footprints), {
            "pointcloud", "dsm", "imagery", "reference_imagery",
        })
        self.assertTrue(all(parts for parts in footprints.values()))

    def test_survey_requests_keeps_role_specific_footprints(self):
        footprints = footprints_by_role(self.outlines)
        survey = {
            "name": "fixture", "elevation": "lidar", "dsm_layer": 1,
            "imagery_layer": 2, "reference_imagery_layer": 3,
        }
        selected = survey_requests("area", footprints, survey, mappings=[])
        requests = {request.role: request.footprints for request in selected["requests"]}
        self.assertEqual(requests["dsm"], tuple(map(tuple, footprints["dsm"])))
        self.assertEqual(requests["imagery"], tuple(map(tuple, footprints["imagery"])))
        self.assertEqual(requests["reference_imagery"],
                         tuple(map(tuple, footprints["reference_imagery"])))

    def test_empty_outlines_are_not_silently_replaced_by_a_region_bbox(self):
        with self.assertRaisesRegex(ValueError, "building outlines"):
            footprints_by_role({"features": []})


if __name__ == "__main__":
    unittest.main()
