# Visualising the Trelleborg Viking ring fortress with LiDAR

![Hillshade of the Trelleborg study area, lit from the northwest](trelleborg-hillshade.png)

Which parts of a known earthwork stand out in a high-resolution terrain model? This ArcGIS Pro toolbox uses Denmark’s 0.4 m LiDAR-derived DTM at Trelleborg to explore that question. The image above shows the project output with illumination from 315° at an altitude of 30°.

## Run the tool

1. Open ArcGIS Pro with the Spatial Analyst extension. Add ArchaeologicalTerrain.atbx to the project and open **Visualise Archaeological Terrain**.
2. Select a single-band projected DTM with horizontal and vertical units in metres. Choose an output folder. To limit the analysis, supply a polygon in the same coordinate system.
3. For the Trelleborg example, enter local relief radii of 5 and 20 metres, hillshade azimuths of 315° and 45°, and a lighting altitude of 30°. Select the included local relief and hillshade .lyrx files for their respective style parameters.
4. Run the tool. Compare the four output GeoTIFFs at the same extent.

Local relief subtracts the mean elevation within a circular neighbourhood from each cell. Changing the radius changes which scales of relief stand out. Switching the illumination direction helps inspect rampart sections facing different directions. Both techniques show the present ground surface, including modern alterations.

The toolbox embeds its execution script. The Python source is included for inspection. Supply your own terrain raster to run the workflow.

Nicolau Kyriacou · NGEN20 programming project · Lund University
