import pytest

from app.routing.geometry import combine_polyline6, decode_polyline6
from app.routing.valhalla import RoutingError


def _encode_polyline6(coordinates):
    previous_latitude = 0
    previous_longitude = 0
    encoded = []
    for longitude, latitude in coordinates:
        scaled_latitude = round(latitude * 1_000_000)
        scaled_longitude = round(longitude * 1_000_000)
        for delta in (
            scaled_latitude - previous_latitude,
            scaled_longitude - previous_longitude,
        ):
            value = ~(delta << 1) if delta < 0 else delta << 1
            while value >= 0x20:
                encoded.append(chr((0x20 | (value & 0x1F)) + 63))
                value >>= 5
            encoded.append(chr(value + 63))
        previous_latitude = scaled_latitude
        previous_longitude = scaled_longitude
    return "".join(encoded)


def test_polyline6_decodes_to_geojson_longitude_latitude_order():
    expected = [(79.888283, 6.869968), (79.926608, 6.847278)]
    shape = _encode_polyline6(expected)

    assert decode_polyline6(shape) == expected


def test_multiple_legs_remove_shared_and_consecutive_duplicate_points():
    first_leg = _encode_polyline6([(79.8, 6.8), (79.81, 6.81)])
    second_leg = _encode_polyline6([(79.81, 6.81), (79.82, 6.82)])

    assert combine_polyline6((first_leg, second_leg)) == [
        (79.8, 6.8),
        (79.81, 6.81),
        (79.82, 6.82),
    ]


@pytest.mark.parametrize("shape", ["_", "\uffff"])
def test_malformed_polyline6_is_rejected(shape):
    with pytest.raises(RoutingError) as error:
        decode_polyline6(shape)

    assert error.value.code == "INVALID_ROUTING_RESPONSE"


def test_polyline6_rejects_out_of_range_latitude_and_degenerate_lines():
    out_of_range = _encode_polyline6([(79.8, 91.0), (79.81, 91.01)])
    with pytest.raises(RoutingError, match="out-of-range"):
        decode_polyline6(out_of_range)

    repeated = _encode_polyline6([(79.8, 6.8), (79.8, 6.8)])
    with pytest.raises(RoutingError) as error:
        decode_polyline6(repeated)
    assert error.value.code == "MISSING_ROUTE_GEOMETRY"
