-- Migración aditiva v0.2. No borra filas ni el territorio de demostración.
-- La geometría queda sin typmod de SRID para admitir el marco local y UTM 19S.

ALTER TABLE territory DROP CONSTRAINT IF EXISTS territory_synthetic_check;
ALTER TABLE territory ADD COLUMN IF NOT EXISTS mode text NOT NULL DEFAULT 'sintetico';
ALTER TABLE territory ADD COLUMN IF NOT EXISTS crs_visual text NOT NULL DEFAULT 'local:sin_globo';
ALTER TABLE territory ADD COLUMN IF NOT EXISTS srid integer NOT NULL DEFAULT 0;

ALTER TABLE layer_catalog ADD COLUMN IF NOT EXISTS organism text NOT NULL DEFAULT 'laboratorio';
ALTER TABLE layer_catalog ADD COLUMN IF NOT EXISTS source_url text NOT NULL DEFAULT '';
ALTER TABLE layer_catalog ADD COLUMN IF NOT EXISTS checksum_sha256 text NOT NULL DEFAULT '';
ALTER TABLE layer_catalog ADD COLUMN IF NOT EXISTS kind text NOT NULL DEFAULT 'simulada';
ALTER TABLE layer_catalog ADD COLUMN IF NOT EXISTS transformations text NOT NULL DEFAULT '';
ALTER TABLE layer_catalog ADD COLUMN IF NOT EXISTS nodata text NOT NULL DEFAULT 'no_aplica';
ALTER TABLE layer_catalog ADD COLUMN IF NOT EXISTS downloaded_at timestamptz;

ALTER TABLE cell ADD COLUMN IF NOT EXISTS observed_at timestamptz;
ALTER TABLE cell ADD COLUMN IF NOT EXISTS ring_wgs84 text;
UPDATE cell
SET observed_at = territory.observed_at
FROM territory
WHERE cell.territory_id = territory.territory_id
  AND cell.observed_at IS NULL;

DROP INDEX IF EXISTS cell_geom_gix;
ALTER TABLE cell ALTER COLUMN geom TYPE geometry USING geom::geometry;
CREATE INDEX IF NOT EXISTS cell_geom_gix ON cell USING GIST (geom);

ALTER TABLE road_edge ADD COLUMN IF NOT EXISTS oneway boolean NOT NULL DEFAULT false;
ALTER TABLE road_edge ADD COLUMN IF NOT EXISTS a_wgs84 text;
ALTER TABLE road_edge ADD COLUMN IF NOT EXISTS b_wgs84 text;
DROP INDEX IF EXISTS road_edge_geom_gix;
ALTER TABLE road_edge ALTER COLUMN geom TYPE geometry USING geom::geometry;
CREATE INDEX IF NOT EXISTS road_edge_geom_gix ON road_edge USING GIST (geom);

ALTER TABLE safe_zone ADD COLUMN IF NOT EXISTS closed boolean NOT NULL DEFAULT false;
ALTER TABLE safe_zone ADD COLUMN IF NOT EXISTS closure_reason text;
ALTER TABLE safe_zone ADD COLUMN IF NOT EXISTS capacity_available double precision;
ALTER TABLE safe_zone ADD COLUMN IF NOT EXISTS reviewed_at timestamptz;
ALTER TABLE safe_zone ADD COLUMN IF NOT EXISTS lon double precision;
ALTER TABLE safe_zone ADD COLUMN IF NOT EXISTS lat double precision;
DROP INDEX IF EXISTS safe_zone_geom_gix;
ALTER TABLE safe_zone ALTER COLUMN geom TYPE geometry USING geom::geometry;
CREATE INDEX IF NOT EXISTS safe_zone_geom_gix ON safe_zone USING GIST (geom);

ALTER TABLE origin_point ADD COLUMN IF NOT EXISTS lon double precision;
ALTER TABLE origin_point ADD COLUMN IF NOT EXISTS lat double precision;
ALTER TABLE origin_point ALTER COLUMN geom TYPE geometry USING geom::geometry;

ALTER TABLE cell_index ALTER COLUMN susceptibility DROP NOT NULL;
ALTER TABLE cell_index ALTER COLUMN alert_level DROP NOT NULL;
