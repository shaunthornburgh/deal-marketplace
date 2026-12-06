# Outcode positions

`outcodes.csv` holds one approximate position (latitude, longitude) per UK outcode
(postcode district). Location radii in partner criteria and investor requirements
measure the distance between outcodes using it (feature 19).

- Source: `postcodes.csv` from https://github.com/Gibbs/uk-postcodes (archived 2018),
  reduced to the `outcode`, `latitude` and `longitude` columns.
- Licence: CC0-1.0 (public domain dedication). The source repository does not name
  its upstream data.
- 2,856 outcodes. An outcode missing from this file still matches exactly, but
  cannot carry a radius.
