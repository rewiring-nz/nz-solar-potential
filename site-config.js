// PER-DEPLOYMENT settings: the one front-end file meant to differ between
// deployments (this Queenstown Lakes site and the national/Wellington one).
// A per-site default view and data location cannot live in the shared page,
// so they live here.
//
// Loaded synchronously before the map is constructed, so there is no visible
// jump from a wrong starting view to the right one.
window.SITE = {
  // Bumped on every DEPLOY of this site's data: the ?v= param is the only
  // thing that makes a browser re-fetch the data files and pmtiles, whose
  // URLs are otherwise identical across builds.
  dataVersion: "99",
  // Where the data lives: one folder per release in the tiles bucket
  // (tools/publish_served.py). Rolling back is pointing this at an older
  // version folder that is still there (the newest three are kept).
  dataBase: "https://storage.googleapis.com/solar-potential-map-tiles/v99/",
  // The Electricity Authority network region whose home prices the bill
  // model uses (regional_prices.js): 34 = Queenstown (Aurora Energy).
  priceRegion: 34,
  // Map areas on another network: Aurora's Central Otago network covers
  // Wanaka, Albert Town, Hawea, Cromwell and Bannockburn (35). Kingston's
  // supply is on the PowerNet-managed Southland network (2025 outage
  // reports), so The Power Company's region (38) -- inferred, not confirmed
  // by a network map. Every other area is Queenstown (34).
  priceRegionByArea: {
    wanaka_town: 35, wanaka_west: 35, wanaka_albert_town: 35, hawea: 35,
    cromwell_east: 35, cromwell_west: 35, bannockburn: 35,
    kingston: 38,
    // Regions outside the district, keyed by their LINZ locality id (the
    // building's `sr`). Island Bay is on Wellington Electricity (23).
    // Hillcrest, on Auckland's North Shore, is on Vector's northern network,
    // which the Electricity Authority prices as Waitemata (3) -- inferred
    // from the network's extent, not confirmed against a price map.
    "wellington-city/wellington/island-bay": 23,
    "auckland/auckland/hillcrest": 3,
    // Somerfield is on Orion's network: Central Canterbury (30).
    "christchurch-city/christchurch/somerfield": 30,
    // Cashmere is also on Orion's network.
    "christchurch-city/christchurch/cashmere": 30,
  },
  // A locality id without an entry above takes its council's region (the
  // first part of the id). Wellington Electricity's network (23) is Wellington
  // City, Porirua and the Hutt Valley. Kapiti (Electra) and Wairarapa
  // (Powerco) are other networks: add them here before their areas are served.
  priceRegionByCouncil: {
    "wellington-city": 23, "porirua-city": 23,
    "lower-hutt-city": 23, "upper-hutt-city": 23,
  },
  defaultView: { center: [168.6620, -45.0320], zoom: 15.5 },
  // Areas offered in the search box, ranked above street addresses.
  towns: [
    ["Queenstown", 168.6626, -45.0312, 14.5], ["Frankton", 168.7380, -45.0230, 14.5],
    ["Fernhill", 168.6350, -45.0400, 15], ["Sunshine Bay", 168.6210, -45.0430, 15],
    ["Arthurs Point", 168.6960, -44.9820, 14.5], ["Arrowtown", 168.8110, -44.9430, 14.5],
    ["Millbrook", 168.7950, -44.9500, 15], ["Lake Hayes", 168.8100, -44.9800, 13.8],
    ["Speargrass Flat", 168.7800, -44.9700, 14], ["Kelvin Heights", 168.7000, -45.0380, 14.5],
    ["Jacks Point", 168.7420, -45.0870, 14.5], ["Hanley's Farm", 168.7510, -45.0680, 14.8],
    ["Quail Rise", 168.7470, -45.0000, 15], ["Shotover Country", 168.7560, -44.9950, 14.8],
    ["Lake Hayes Estate", 168.7610, -44.9880, 14.8], ["Queenstown Airport", 168.7390, -45.0210, 15],
    ["Kingston", 168.7180, -45.3380, 15], ["Wanaka", 169.1330, -44.7000, 14.5],
    ["Albert Town", 169.2100, -44.6820, 15], ["Hawea", 169.2550, -44.6150, 14.5],
    ["Cromwell", 169.1970, -45.0400, 14.5], ["Bannockburn", 169.1580, -45.0880, 15],
    ["Glenorchy", 168.3870, -44.8500, 15], ["Kinloch", 168.3500, -44.8390, 15.5],
    // Test regions outside the district (2 Dec 2026), toward a national map.
    ["Island Bay, Wellington", 174.7712, -41.3381, 15], ["Hillcrest, Auckland", 174.7364, -36.7924, 15],
    ["Somerfield, Christchurch", 172.6240, -43.5627, 15],
    ["Cashmere, Christchurch", 172.6347, -43.5737, 15]
  ],
  // 3D obstruction boxes take their top from the LiDAR inside them, never
  // below 0.15 m over the roof plane (buildings3d.js OBST_TOP_DSM). On the
  // 794 boxes in central Queenstown the top's area-weighted gap to the LiDAR
  // falls from 0.84 m to 0.64 m; boxes more than 0.5 m off from 23% to 13.5%.
  obstTopFromDsm: true,
  name: "Queenstown Lakes",
};
