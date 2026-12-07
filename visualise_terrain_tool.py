# -*- coding: utf-8 -*-
"""NGEN20 - Visualise Archaeological Terrain.

Author: Nicolau Kyriacou

Paste this complete script into the Execution tab of VisualiseTerrain (.atbx).
Run it through the geoprocessing tool interface, not with notebook %run.

Required parameter order (zero-based indices):
0 input_dtm       Raster Layer, Required, Input
1 output_folder   Folder, Required, Input
2 radii_m         Double, multivalue, Required, Input (default: 5;20)
3 azimuths        Double, multivalue, Required, Input (default: 315;45)
4 altitude        Double, Required, Input (default: 30)
5 study_area      Feature Layer, Polygon filter, Optional, Input
6 relief_style    Layer File, Required, Input
7 hillshade_style Layer File, Required, Input
8 output_rasters  Raster Layer, multivalue, Derived, Output

Requirements:
- ArcGIS Pro with Spatial Analyst available.
- A single-band terrain raster with projected XY units and Z values in metres.
- The optional polygon must use the same horizontal coordinate system as the DTM.
- Both style files must contain suitable raster symbology.

Processing:
Local relief = input elevation minus the circular neighbourhood mean.
Hillshades use the selected azimuths and altitude, no cast shadows, and Z factor 1.
With a study area, process its bounding rectangle plus a margin before masking
final results to the polygon. Polygon layer selections and definition queries
are respected. The margin cannot restore missing input coverage or NoData cells.
Outputs are GeoTIFFs with unique filenames; previous results are preserved.

Interpretation:
These visualisations depict the present surface, including modern alterations.
They support visual inspection; they do not automatically identify archaeology.

Validation status:
Tested in ArcGIS Pro with and without a study-area polygon.
Full-extent and polygon-clipped outputs had minimum and maximum
differences of zero on their shared valid cells for both local
relief radii and both hillshade azimuths.
A zero radius was correctly rejected before raster processing.
The copied toolbox successfully generated all four outputs using
the copied test data and style files in a different folder.

Esri API references:
https://pro.arcgis.com/en/pro-app/latest/tool-reference/spatial-analyst/focal-statistics.htm
https://pro.arcgis.com/en/pro-app/latest/tool-reference/spatial-analyst/extract-by-mask.htm
https://pro.arcgis.com/en/pro-app/latest/tool-reference/data-management/apply-symbology-from-layer.htm
"""

import math
import os
import uuid
import arcpy
from arcpy.sa import (
    Raster, NbrCircle, FocalStatistics, Hillshade,
    ExtractByRectangle, ExtractByMask,
)


def read_numbers(index, label):
    """Convert a multivalue input (5;20) into a list of numbers."""
    text = arcpy.GetParameterAsText(index)
    try:
        values = [float(part.strip().strip("'\"")) for part in text.split(";")]
    except ValueError as error:
        raise ValueError(f"{label}: enter valid numeric values.") from error
    if not values or not all(math.isfinite(value) for value in values):
        raise ValueError(f"{label}: at least one finite number is required.")
    # Remove duplicates while preserving the user-specified order.
    return list(dict.fromkeys(values))


def number_tag(value):
    """Format a number for a filename: 5.5 becomes 5p5."""
    return str(value).removesuffix(".0").replace(".", "p")


def save_result(result, filename, folder, polygon):
    """Mask only the final result and save it to a new file."""
    if polygon:
        polygon_extent = arcpy.Describe(polygon).extent
        with arcpy.EnvManager(extent=polygon_extent):
            result = ExtractByMask(result, polygon, "INSIDE", polygon_extent)
            path = arcpy.CreateUniqueName(filename, folder)
            result.save(path)
    else:
        path = arcpy.CreateUniqueName(filename, folder)
        result.save(path)
    arcpy.AddMessage(f"Raster saved: {path}")
    return path


def styled_layer(path, name, style_path, run_id):
    """Create an output layer and apply the style while retaining its ranges."""
    layer = arcpy.management.MakeRasterLayer(path, name + "_" + run_id).getOutput(0)
    result = arcpy.management.ApplySymbologyFromLayer(
        layer, style_path, update_symbology="MAINTAIN"
    )
    return result.getOutput(0)


def main():
    # 1. Read interface parameters using the indices listed above.
    input_dtm = arcpy.GetParameterAsText(0)
    output_folder = arcpy.GetParameterAsText(1)
    radii = read_numbers(2, "Local relief radii")
    azimuths = read_numbers(3, "Hillshade azimuths")
    altitude = float(arcpy.GetParameterAsText(4))
    study_area = arcpy.GetParameterAsText(5)
    relief_style = arcpy.GetParameterAsText(6)
    hillshade_style = arcpy.GetParameterAsText(7)

    # 2. Validate inputs and parameters before processing.
    if not arcpy.Exists(input_dtm):
        raise ValueError("The input DTM could not be found.")
    if not os.path.isdir(output_folder):
        raise ValueError("Output folder must be an existing directory.")
    for style_path in [relief_style, hillshade_style]:
        if not os.path.isfile(style_path):
            raise ValueError(f"Style file not found: {style_path}")
        template = arcpy.mp.LayerFile(style_path)
        if not any(layer.isRasterLayer for layer in template.listLayers()):
            raise ValueError(f"The style file must contain a raster layer: {style_path}")
    if any(radius <= 0 for radius in radii):
        raise ValueError("Local relief radii must be greater than zero.")
    if any(not 0 <= azimuth < 360 for azimuth in azimuths):
        raise ValueError("Azimuths must be at least 0 and less than 360 degrees.")
    if not math.isfinite(altitude) or not 0 < altitude <= 90:
        raise ValueError("Sun altitude must be greater than 0 and no greater than 90 degrees.")

    dtm = Raster(input_dtm)
    sr = dtm.spatialReference
    if sr.type != "Projected" or abs(sr.metersPerUnit - 1) > 1e-9:
        raise ValueError("The DTM must use a projected coordinate system with metre units.")
    if dtm.bandCount != 1:
        raise ValueError("The DTM must contain a single elevation band.")
    arcpy.AddMessage("Z elevations must be in metres; Z factor is set to 1.")

    if study_area:
        area_info = arcpy.Describe(study_area)
        if area_info.shapeType != "Polygon":
            raise ValueError("Study area must be a polygon layer.")
        # A shared recognised horizontal EPSG code is sufficient here.
        # Full WKT strings can differ in storage-domain metadata even when
        # both datasets use ETRS89 / UTM zone 32N (EPSG:25832).
        same_epsg = (
            sr.factoryCode > 0
            and area_info.spatialReference.factoryCode == sr.factoryCode
        )
        same_definition = (
            area_info.spatialReference.exportToString() == sr.exportToString()
        )
        if not (same_epsg or same_definition):
            raise ValueError(
                "Project the study area to the same horizontal coordinate system as the DTM."
            )
        if int(arcpy.management.GetCount(study_area).getOutput(0)) == 0:
            raise ValueError("The study area contains no usable polygon features.")

    status = arcpy.CheckOutExtension("Spatial")
    if status != "CheckedOut":
        raise RuntimeError(f"Spatial Analyst is unavailable: {status}")

    temporary_polygon = None
    run_id = uuid.uuid4().hex[:8]
    try:
        # 3. Match the DTM grid and override relevant inherited environments.
        with arcpy.EnvManager(
            snapRaster=input_dtm, cellSize=input_dtm, extent=dtm.extent,
            outputCoordinateSystem=sr, mask=None,
            addOutputsToMap=False
        ):
            working_dtm = dtm
            polygon = None
            if study_area:
                # Copy the selected features to obtain their actual combined extent.
                temporary_polygon = arcpy.CreateUniqueName("terrain_aoi", arcpy.env.scratchGDB)
                arcpy.management.CopyFeatures(study_area, temporary_polygon)
                polygon = temporary_polygon
                area = arcpy.Describe(polygon).extent
                source = dtm.extent
                cell = max(dtm.meanCellWidth, dtm.meanCellHeight)
                margin = max(radii) + 2 * cell
                bounds = [
                    max(source.XMin, area.XMin - margin),
                    max(source.YMin, area.YMin - margin),
                    min(source.XMax, area.XMax + margin),
                    min(source.YMax, area.YMax + margin),
                ]
                if bounds[0] >= bounds[2] or bounds[1] >= bounds[3]:
                    raise ValueError("The study area does not overlap the DTM extent.")
                if (area.XMin - margin < source.XMin or area.YMin - margin < source.YMin
                        or area.XMax + margin > source.XMax or area.YMax + margin > source.YMax):
                    arcpy.AddWarning("The DTM does not cover the entire processing margin; results near the DTM boundary may have edge effects.")
            # Convert the coordinates into an ArcPy extent object.
                processing_extent = arcpy.Extent(
                    bounds[0], bounds[1], bounds[2], bounds[3]
                )
                with arcpy.EnvManager(extent=processing_extent):
                    working_dtm = ExtractByRectangle(
                        dtm, processing_extent, "INSIDE"
                    )
                arcpy.AddMessage(f"Study area processing margin: {margin:g} m.")

            output_layers = []
            # Limit calculations to the working rectangle without masking neighbours.
            with arcpy.EnvManager(extent=working_dtm.extent):
                for radius in radii:
                    arcpy.AddMessage(f"Calculating local relief: radius {radius:g} m...")
                    mean = FocalStatistics(working_dtm, NbrCircle(radius, "MAP"), "MEAN", "DATA")
                    relief = working_dtm - mean
                    tag = number_tag(radius)
                    path = save_result(relief, f"local_relief_{tag}m.tif", output_folder, polygon)
                    output_layers.append(styled_layer(path, f"Local_relief_{tag}m", relief_style, run_id))

                for azimuth in azimuths:
                    arcpy.AddMessage(f"Calculating hillshade: azimuth {azimuth:g} degrees...")
                    shaded = Hillshade(working_dtm, azimuth, altitude, "NO_SHADOWS", 1)
                    tag = number_tag(azimuth)
                    path = save_result(shaded, f"hillshade_{tag}_alt{number_tag(altitude)}.tif", output_folder, polygon)
                    output_layers.append(styled_layer(path, f"Hillshade_{tag}", hillshade_style, run_id))

            # 4. Return the styled layers as the multivalue derived output.
            # ArcGIS Pro adds them when adding geoprocessing outputs to the map is enabled.
            arcpy.SetParameter(8, output_layers)
            arcpy.AddMessage(f"Processing complete: {len(output_layers)} rasters generated.")
    finally:
        if temporary_polygon and arcpy.Exists(temporary_polygon):
            arcpy.management.Delete(temporary_polygon)
        arcpy.CheckInExtension("Spatial")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        arcpy.AddError(str(error))
        raise
