-- Esquema local de la cadena nueva v0.1.
-- SRID 0: metros en un marco de ingeniería, no un territorio georreferenciado.
-- La restricción synthetic impide cargar un territorio no marcado como sintético.

CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE IF NOT EXISTS territory (
    territory_id text PRIMARY KEY,
    name text NOT NULL,
    synthetic boolean NOT NULL CHECK (synthetic),
    disclaimer text NOT NULL,
    seed integer NOT NULL,
    cell_size_m double precision NOT NULL,
    crs text NOT NULL,
    formula_version text NOT NULL,
    observed_at timestamptz NOT NULL,
    evaluated_at timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS layer_catalog (
    territory_id text NOT NULL REFERENCES territory(territory_id) ON DELETE CASCADE,
    layer_name text NOT NULL,
    variable text NOT NULL,
    source text NOT NULL,
    license text NOT NULL,
    resolution_m double precision,
    crs text NOT NULL,
    observed_at timestamptz NOT NULL,
    notes text NOT NULL,
    PRIMARY KEY (territory_id, layer_name)
);

CREATE TABLE IF NOT EXISTS cell (
    territory_id text NOT NULL REFERENCES territory(territory_id) ON DELETE CASCADE,
    cell_id text NOT NULL,
    row_i integer NOT NULL,
    col_j integer NOT NULL,
    geom geometry(Polygon, 0) NOT NULL,
    elevation_m double precision NOT NULL,
    ndvi double precision NOT NULL,
    fwi double precision NOT NULL,
    humidity double precision NOT NULL,
    wind_speed_ms double precision NOT NULL,
    wind_from_deg double precision NOT NULL,
    slope_deg double precision NOT NULL,
    PRIMARY KEY (territory_id, cell_id)
);

CREATE INDEX IF NOT EXISTS cell_geom_gix ON cell USING GIST (geom);

CREATE TABLE IF NOT EXISTS road_edge (
    territory_id text NOT NULL REFERENCES territory(territory_id) ON DELETE CASCADE,
    edge_id text NOT NULL,
    corridor text NOT NULL,
    geom geometry(LineString, 0) NOT NULL,
    length_m double precision NOT NULL,
    blocked boolean NOT NULL,
    PRIMARY KEY (territory_id, edge_id)
);

CREATE INDEX IF NOT EXISTS road_edge_geom_gix ON road_edge USING GIST (geom);

CREATE TABLE IF NOT EXISTS safe_zone (
    territory_id text NOT NULL REFERENCES territory(territory_id) ON DELETE CASCADE,
    zone_id text NOT NULL,
    name text NOT NULL,
    geom geometry(Point, 0) NOT NULL,
    water double precision NOT NULL,
    shelter double precision NOT NULL,
    health double precision NOT NULL,
    capacity_persons double precision NOT NULL,
    access double precision NOT NULL,
    PRIMARY KEY (territory_id, zone_id)
);

CREATE INDEX IF NOT EXISTS safe_zone_geom_gix ON safe_zone USING GIST (geom);

CREATE TABLE IF NOT EXISTS origin_point (
    territory_id text NOT NULL REFERENCES territory(territory_id) ON DELETE CASCADE,
    origin_id text NOT NULL,
    name text NOT NULL,
    geom geometry(Point, 0) NOT NULL,
    PRIMARY KEY (territory_id, origin_id)
);

CREATE TABLE IF NOT EXISTS cell_index (
    territory_id text NOT NULL,
    cell_id text NOT NULL,
    formula_version text NOT NULL,
    susceptibility double precision NOT NULL,
    alert_level text NOT NULL,
    computed_at timestamptz NOT NULL,
    PRIMARY KEY (territory_id, cell_id, formula_version),
    FOREIGN KEY (territory_id, cell_id) REFERENCES cell(territory_id, cell_id) ON DELETE CASCADE
);
