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
  dataVersion: "102",
  // Where the data lives: one folder per release in the tiles bucket
  // (tools/publish_served.py). Rolling back is pointing this at an older
  // version folder that is still there (the newest three are kept).
  dataBase: "https://storage.googleapis.com/solar-potential-map-tiles/v102/",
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
    // Every Wellington City suburb is on Wellington Electricity's network (23).
    "wellington-city/wellington/aro-valley": 23,
    "wellington-city/wellington/berhampore": 23,
    "wellington-city/wellington/breaker-bay": 23,
    "wellington-city/wellington/broadmeadows": 23,
    "wellington-city/wellington/brooklyn": 23,
    "wellington-city/wellington/churton-park": 23,
    "wellington-city/wellington/crofton-downs": 23,
    "wellington-city/wellington/glenside": 23,
    "wellington-city/wellington/grenada-north": 23,
    "wellington-city/wellington/grenada-village": 23,
    "wellington-city/wellington/hataitai": 23,
    "wellington-city/wellington/highbury": 23,
    "wellington-city/wellington/houghton-bay": 23,
    "wellington-city/wellington/johnsonville": 23,
    "wellington-city/wellington/kaiwharawhara": 23,
    "wellington-city/wellington/karaka-bays": 23,
    "wellington-city/wellington/karori": 23,
    "wellington-city/wellington/kelburn": 23,
    "wellington-city/wellington/khandallah": 23,
    "wellington-city/wellington/kilbirnie": 23,
    "wellington-city/wellington/kingston": 23,
    "wellington-city/wellington/lyall-bay": 23,
    "wellington-city/wellington/maupuia": 23,
    "wellington-city/wellington/melrose": 23,
    "wellington-city/wellington/miramar": 23,
    "wellington-city/wellington/moa-point": 23,
    "wellington-city/wellington/mornington": 23,
    "wellington-city/wellington/mount-cook": 23,
    "wellington-city/wellington/mount-victoria": 23,
    "wellington-city/wellington/newlands": 23,
    "wellington-city/wellington/newtown": 23,
    "wellington-city/wellington/ngaio": 23,
    "wellington-city/wellington/ngauranga": 23,
    "wellington-city/wellington/northland": 23,
    "wellington-city/wellington/oriental-bay": 23,
    "wellington-city/wellington/paparangi": 23,
    "wellington-city/wellington/pipitea": 23,
    "wellington-city/wellington/rongotai": 23,
    "wellington-city/wellington/roseneath": 23,
    "wellington-city/wellington/seatoun": 23,
    "wellington-city/wellington/southgate": 23,
    "wellington-city/wellington/strathmore-park": 23,
    "wellington-city/wellington/tawa": 23,
    "wellington-city/wellington/te-aro": 23,
    "wellington-city/wellington/thorndon": 23,
    "wellington-city/wellington/vogeltown": 23,
    "wellington-city/wellington/wadestown": 23,
    "wellington-city/wellington/wellington-central": 23,
    "wellington-city/wellington/wilton": 23,
    "wellington-city/wellington/woodridge": 23,
    "wellington-city/wellington/owhiro-bay": 23,
    "auckland/auckland/hillcrest": 3,
    // Somerfield is on Orion's network: Central Canterbury (30).
    "christchurch-city/christchurch/somerfield": 30,
    // Cashmere is also on Orion's network.
    "christchurch-city/christchurch/cashmere": 30,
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
    ["Island Bay, Wellington", 174.7726, -41.3381, 15], ["Hillcrest, Auckland", 174.7364, -36.7924, 15],
    ["Somerfield, Christchurch", 172.6240, -43.5627, 15],
    ["Cashmere, Christchurch", 172.6347, -43.5737, 15],
    // Wellington City, suburb by suburb (15 Dec 2026).
    ["Wellington", 174.7772, -41.2889, 13.5],
    ["Aro Valley, Wellington", 174.7691, -41.2944, 15], ["Berhampore, Wellington", 174.778, -41.3191, 15],
    ["Breaker Bay, Wellington", 174.8235, -41.3312, 15], ["Broadmeadows, Wellington", 174.7953, -41.2344, 15],
    ["Brooklyn, Wellington", 174.7646, -41.3121, 15], ["Churton Park, Wellington", 174.8061, -41.2097, 15],
    ["Crofton Downs, Wellington", 174.7649, -41.2566, 15], ["Glenside, Wellington", 174.8202, -41.2051, 15],
    ["Grenada North, Wellington", 174.8353, -41.1872, 15], ["Grenada Village, Wellington", 174.824, -41.2062, 15],
    ["Hataitai, Wellington", 174.7962, -41.3026, 15], ["Highbury, Wellington", 174.7573, -41.2928, 15],
    ["Houghton Bay, Wellington", 174.7832, -41.3352, 15], ["Johnsonville, Wellington", 174.8028, -41.2234, 15],
    ["Kaiwharawhara, Wellington", 174.7883, -41.255, 15], ["Karaka Bays, Wellington", 174.8287, -41.3058, 15],
    ["Karori, Wellington", 174.7375, -41.2865, 15], ["Kelburn, Wellington", 174.7722, -41.289, 15],
    ["Khandallah, Wellington", 174.791, -41.2478, 15], ["Kilbirnie, Wellington", 174.7956, -41.3198, 15],
    ["Kingston, Wellington", 174.7638, -41.3224, 15], ["Lyall Bay, Wellington", 174.793, -41.3263, 15],
    ["Maupuia, Wellington", 174.8222, -41.3082, 15], ["Melrose, Wellington", 174.7912, -41.3252, 15],
    ["Miramar, Wellington", 174.8208, -41.3151, 15], ["Moa Point, Wellington", 174.8114, -41.3368, 15],
    ["Mornington, Wellington", 174.7656, -41.3184, 15], ["Mount Cook, Wellington", 174.7755, -41.2986, 15],
    ["Mount Victoria, Wellington", 174.7826, -41.2953, 15], ["Newlands, Wellington", 174.8192, -41.2255, 15],
    ["Newtown, Wellington", 174.779, -41.3133, 15], ["Ngaio, Wellington", 174.7745, -41.25, 15],
    ["Ngauranga, Wellington", 174.806, -41.2462, 15], ["Northland, Wellington", 174.7596, -41.2813, 15],
    ["Oriental Bay, Wellington", 174.7886, -41.2929, 15], ["Paparangi, Wellington", 174.8167, -41.2183, 15],
    ["Pipitea, Wellington", 174.7777, -41.2749, 15], ["Rongotai, Wellington", 174.8036, -41.3216, 15],
    ["Roseneath, Wellington", 174.7997, -41.2923, 15], ["Seatoun, Wellington", 174.8266, -41.3223, 15],
    ["Southgate, Wellington", 174.7788, -41.3358, 15], ["Strathmore Park, Wellington", 174.8209, -41.327, 15],
    ["Tawa, Wellington", 174.8278, -41.1687, 15], ["Te Aro, Wellington", 174.7758, -41.2951, 15],
    ["Thorndon, Wellington", 174.7773, -41.2758, 15], ["Vogeltown, Wellington", 174.7678, -41.3129, 15],
    ["Wadestown, Wellington", 174.7741, -41.2626, 15], ["Wellington Central, Wellington", 174.7745, -41.2878, 15],
    ["Wilton, Wellington", 174.762, -41.2738, 15], ["Woodridge, Wellington", 174.8317, -41.2173, 15],
    ["Ōwhiro Bay, Wellington", 174.7631, -41.3387, 15]
  ],
  // 3D obstruction boxes take their top from the LiDAR inside them, never
  // below 0.15 m over the roof plane (buildings3d.js OBST_TOP_DSM). On the
  // 794 boxes in central Queenstown the top's area-weighted gap to the LiDAR
  // falls from 0.84 m to 0.64 m; boxes more than 0.5 m off from 23% to 13.5%.
  obstTopFromDsm: true,
  name: "Queenstown Lakes",
};
