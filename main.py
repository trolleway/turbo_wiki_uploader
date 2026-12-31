import sys
import datetime
from PyQt6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QLabel, 
                             QLineEdit, QPushButton, QFileDialog, QTextEdit, QListWidget, QListWidgetItem, 
                             QTextBrowser, QMessageBox, QHBoxLayout,QTabWidget,QMainWindow)

from PyQt6.QtWebChannel import QWebChannel
from PyQt6.QtCore import QThread, QTimer, QObject, pyqtSlot, pyqtSignal, QEvent
from PyQt6.QtGui import QPixmap,QIcon
from PyQt6.QtCore import Qt,QUrl,pyqtSlot
from PyQt6.QtGui import QAction, QKeySequence


from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWebEngineCore import QWebEnginePage
from PyQt6.QtWebChannel import QWebChannel



from tutorial import TutorialWizard 
 
import mwclient
import keyring
from exif import Image as ExifImage
from exif_helper import ExifReader
import requests
import os
import shutil
import html

from PyQt6.QtCore import QSettings

from description_worker import DescriptionGenerationThread
from wikidata_search_widget import WikidataSearchWidget


ORG_NAME = "trolleway"
APP_NAME = "turbo_wiki_uploader"

YELLOW4FORM = "#F8F0B1"
BLACK4FORM = "#000000"
GRAY4FORM = "#8B8B8BFF"
USERAGENT = 'TurboWikiUploader/1.0  (trolleway@yandex.ru)'


class UploadThread(QThread):
    log_signal = pyqtSignal(str)
    finished_signal = pyqtSignal(bool)

    def __init__(self, username, password, file_path, file_name, short_description,long_description, depicts,locations):
        super().__init__()
        self.username = username
        self.password = password
        self.file_path = file_path
        self.file_name = file_name
        self.long_description = long_description 
        self.short_description = short_description 
        self.depicts = depicts
        self.locations = locations
        #self.preset = 'place'

    def run(self):
        try:
            self.log_signal.emit("Connecting to Wikimedia Commons...")
            site = mwclient.Site('commons.wikimedia.org', clients_useragent=USERAGENT)
            site.login(self.username, self.password)
            self.log_signal.emit("Login successful.")
            
            
            print(f'{self.depicts=}')
            print(f'{self.locations=}')



            self.log_signal.emit(f"Uploading {self.file_name}...")
            

            with open(self.file_path, 'rb') as f:
                site.upload(f, self.file_name, self.long_description, ignore=False)
            
            self.log_signal.emit("Upload complete..")
            # 4. Execute the raw API Call (Updates descriptions and claims in one go)

            self.log_signal.emit("generate payload for Structured Data (Labels/Claims)...")
            
            payload = {}

            # Add English Description to SDC if text is provided
            if self.short_description.strip():
                payload['labels'] = {
                    'en': {
                        'language': 'en',
                        'value': self.short_description.strip()
                    }
                }
            payload['claims']={}
            if hasattr(self, 'locations') and self.locations:
                payload['claims']['P1071'] = []
                
                qid = self.locations
                clean_qid = qid.strip()
                if clean_qid.startswith('Q'):
                    payload['claims']['P1071'].append({
                        'mainsnak': {
                            'snaktype': 'value',
                            'property': 'P1071',
                            'datavalue': {
                                'value': {
                                    'entity-type': 'item',
                                    'id': clean_qid
                                },
                                'type': 'wikibase-entityid'
                            }
                        },
                        'type': 'statement',
                        'rank': 'normal'
                    })    
                        
            if hasattr(self, 'depicts') and self.depicts:
                payload['claims']['P180'] = []
                
                for qid in self.depicts:
                    clean_qid = qid.strip()
                    if clean_qid.startswith('Q'):
                        payload['claims']['P180'].append({
                            'mainsnak': {
                                'snaktype': 'value',
                                'property': 'P180',
                                'datavalue': {
                                    'value': {
                                        'entity-type': 'item',
                                        'id': clean_qid
                                    },
                                    'type': 'wikibase-entityid'
                                }
                            },
                            'type': 'statement',
                            'rank': 'normal'
                        })    
                    
            token = site.get_token('csrf')
            entity_id = f"M{site.images[self.file_name].pageid}"
            # 4. Execute the raw API Call (Updates descriptions and claims in one go)
            if payload:
            
                self.log_signal.emit("Writing Structured Data (Labels/Claims)...")
                site.api('wbeditentity', 
                         id=entity_id, 
                         data=json.dumps(payload), 
                         token=token)
                self.log_signal.emit("Structured Data updated successfully!")
            else:
                self.log_signal.emit("No SDC data (text or GPS) to write.")

            self.log_signal.emit("Structured Data updated!")

            uploaded_folder_path = os.path.join(
                os.path.dirname(self.file_path), "commons_uploaded"
            )
            self.move_file_to_uploaded_dir(self.file_path, uploaded_folder_path)

            self.log_signal.emit("Done.")
            url="https://commons.wikimedia.org/wiki/File:"+self.file_name
            safe_url = html.escape(url)
            self.log_signal.emit(f'<a href="{safe_url}">{url}</a>')
            self.finished_signal.emit(True)

            
        except Exception as e:
            # e.code holds 'fileexists-no-change'
            if e.code in ('fileexists-no-change','invalid-entity-id'):
                self.log_signal.emit(f"MediaWiki API Error ({e.code}): {e.info}")
                self.log_signal.emit("This file is an exact duplicate already on Commons.")
                self.finished_signal.emit(True)
        
        
            else:
                # Send other API errors (e.g., bad permissions, throttled)
                self.log_signal.emit(f"MediaWiki API Error ({e.code}): {e.info}")
                self.finished_signal.emit(False)
                QMessageBox.critical(self, "Failed", "An error occurred. Check the log.")        

        '''except Exception as e:
            self.log_signal.emit(f"Error: {str(e)}")
            self.finished_signal.emit(False)
            QMessageBox.critical(self, "Failed", "An error occurred. Check the log.")
        '''
        
        
    def move_file_to_uploaded_dir(self, filename, uploaded_folder_path):
        # move uploaded file to subfolder
        if not os.path.exists(uploaded_folder_path):
            os.makedirs(uploaded_folder_path)
        shutil.move(
            filename, os.path.join(uploaded_folder_path, os.path.basename(filename))
        )        
        






# Helper to format JSON for the API if mwclient doesn't auto-dump
import json
def import_json(d):
    return json.dumps(d)
    

class JavaScriptHandler(QObject):
    coordinatesUpdated = pyqtSignal(str, str)
    mapMoved = pyqtSignal(str, str, int)
    urlCopied = pyqtSignal(str)
    
    @pyqtSlot(str, str)
    def coordinatesUpdatedSlot(self, lat, lng):
        self.coordinatesUpdated.emit(lat, lng)
        
        
    @pyqtSlot(str, str, int)
    def mapMovedSlot(self, lat, lng, zoom):
        self.mapMoved.emit(lat, lng, zoom)
    
    @pyqtSlot(str)
    def wikidataPointClickedSlot(self, url):
        self.urlCopied.emit(url)
        
class CustomWebEnginePage(QWebEnginePage):
    def javaScriptConsoleMessage(self, level, message, line_number, source_id):
        print(f"JavaScript console message: {message} (line: {line_number})")
        
class MapWidget(QWebEngineView):
    def __init__(self):
        super().__init__()
        self.setPage(CustomWebEnginePage(self))
        self.channel = QWebChannel()
        self.jsHandler = JavaScriptHandler()
        
        self.channel.registerObject("jsHandler", self.jsHandler)
        self.page().setWebChannel(self.channel)
        
        self.setHtml(self.get_initial_map())
        
    def get_initial_map(self):
        leaflet_html = """
        <!DOCTYPE html>
        <html>
        <head>
            <title>Leaflet Map</title>
            <meta charset="utf-8" />
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
            <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
            <script src="qrc:///qtwebchannel/qwebchannel.js"></script>
            <style> #map { width: 100%; height: 100%; } 
            .leaflet-control-attribution svg {
    display: none !important;
}<!-- мне страшно -->
            .leaflet-control-attribution a[href^="https://leafletjs.com"]::before {
    content: "";
    display: inline;
            }
            .wd-point-icon {
                background: transparent;
                border: none;
            }
            .wd-point-icon .wd-label {
    background: rgba(255, 255, 255, 0.92);
    border: 1px solid #666;
    border-radius: 4px;
    padding: 1px 5px;
    font: 11px/1.4 sans-serif;
    color: #222;
    white-space: nowrap;
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.3);
    cursor: pointer;
    display: inline-block;
    transform: translate(-50%, -100%);
}
            .addr-point-icon {
                background: transparent;
                border: none;
            }
            .addr-point-icon .addr-label {
    background: rgba(212, 240, 255, 0.95);
    border: 1px solid #1a5f9e;
    border-radius: 4px;
    padding: 1px 5px;
    font: 11px/1.4 sans-serif;
    color: #0b3d6b;
    white-space: nowrap;
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.3);
    cursor: pointer;
    display: inline-block;
    transform: translate(-50%, -100%);
}</style>
        </head>
        <body>
            <div id="map" style="height: 380px"></div> <!-- height: 500px; -->

            <script>
                var map = L.map('map', {
                    wheelPxPerZoomLevel: 10
                }).setView([50.666, 20.666], 3);
                
                L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
                    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
                }).addTo(map);
                
                var markers = [];
                var wikidataLayer = L.layerGroup().addTo(map);
                var addressLayer = L.layerGroup();
                L.control.layers(null, {
                    'Wikidata entities near center': wikidataLayer,
                    'Addresses (addr:street + addr:housenumber)': addressLayer
                }, { position: 'topright', collapsed: true }).addTo(map);
                
                new QWebChannel(qt.webChannelTransport, function(channel) {
                    window.jsHandler = channel.objects.jsHandler;
                    console.log("Channel initialized");
                });
                
                function removeMarkers() {
                    for (var i = 0; i < markers.length; i++) {
                        map.removeLayer(markers[i]);
                    }
                    markers = [];
                }
                
                function addMarker(position, draggable=true) {
                    // Custom marker icon
                    var imageIcon = L.icon({
                        iconUrl: 'data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMzAiIGhlaWdodD0iMjAiIHZpZXdCb3g9IjAgMCAzMCAyMCIgZmlsbD0ibm9uZSIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj4KPHJlY3Qgd2lkdGg9IjMwIiBoZWlnaHQ9IjIwIiBmaWxsPSIjQjU2RDJEIi8+Cjwvc3ZnPgo=',
                        iconSize: [20, 20],
                        iconAnchor: [10, 10]
                    });
                    
                    var marker = L.marker(position, {
                        draggable: draggable,
                        autoPan: true,
                        icon: imageIcon
                    }).addTo(map);
                    
                    if (draggable) {
                        marker.on('dragend', function(e) {
                            var coords = e.target.getLatLng();

                            if (window.jsHandler) {
                                window.jsHandler.coordinatesUpdatedSlot(
                                    coords.lat.toFixed(7), 
                                    coords.lng.toFixed(7)
                                );
                            }
                        });
                        
                        map.on('click', function(e) {
                            var clickCoords = e.latlng;
                            marker.setLatLng(clickCoords);
                            marker.fire('dragend', { target: marker });

                        });
                    }
                    
                    markers.push(marker);
                }
                
                function setMapView(position, zoom) {
                    map.setView(position, zoom);
                }
                
                var nearbyTimer = null;
                var nearbyAbort = null;
                
                var addressTimer = null;
                var addressAbort = null;
                var preset = 'place';
                
                function escapeHtml(text) {
                    var div = document.createElement('div');
                    div.textContent = text;
                    return div.innerHTML;
                }
                
                function renderWikidataPoints(bindings) {
                    wikidataLayer.clearLayers();
                    bindings.forEach(function(b) {
                        if (!b.item || !b.coord) return;
                        var qid = b.item.value.split('/').pop();
                        var entityUrl = 'https://www.wikidata.org/wiki/' + qid;
                        var coordMatch = b.coord.value.match(/Point\\(([-\\d.]+) ([-\\d.]+)\\)/);
                        if (!coordMatch) return;
                        var lng = parseFloat(coordMatch[1]);
                        var lat = parseFloat(coordMatch[2]);
                        var label = (b.itemLabel && b.itemLabel.value) ? b.itemLabel.value : qid;
                        
                        var icon = L.divIcon({
                            className: 'wd-point-icon',
                            html: '<div class="wd-label">' + escapeHtml(label) + '</div>',
                            iconSize: null,
                            iconAnchor: [0, 0]
                        });
                        
                        var marker = L.marker([lat, lng], { icon: icon }).addTo(wikidataLayer);
                        marker.bindTooltip(qid, { direction: 'top', opacity: 0.95 });
                        marker.on('click', function(e) {
                            L.DomEvent.stopPropagation(e);
                            if (window.jsHandler) {
                                window.jsHandler.wikidataPointClickedSlot(entityUrl);
                            }
                        });
                    });
                }
                
                function fetchWikidataNear(center) {
                    if (nearbyAbort) {
                        nearbyAbort.abort();
                    }
                    nearbyAbort = new AbortController();
                    var signal = nearbyAbort.signal;
                    
                    var query = 'SELECT DISTINCT ?item ?itemLabel ?coord WHERE {' +
                        '  SERVICE wikibase:around {' +
                        '    ?item wdt:P625 ?coord .' +
                        '    bd:serviceParam wikibase:center "Point(' + center.lng.toFixed(5) + ' ' + center.lat.toFixed(5) + ')"^^geo:wktLiteral .' +
                        '    bd:serviceParam wikibase:radius "1" .' +
                        '  }' +
                        '  SERVICE wikibase:label { bd:serviceParam wikibase:language "en". }' +
                        '}' +
                        '';
                        //LIMIT 100
                    
                    var url = 'https://query.wikidata.org/sparql?format=json&query=' + encodeURIComponent(query);
                    
                    fetch(url, { headers: { 'Accept': 'application/sparql-results+json' }, signal: signal })
                        .then(function(response) {
                            if (!response.ok) {
                                throw new Error('SPARQL request failed: ' + response.status);
                            }
                            return response.json();
                        })
                        .then(function(data) {
                            var bindings = (data.results && data.results.bindings) || [];
                            renderWikidataPoints(bindings);
                        })
                        .catch(function(err) {
                            if (err.name === 'AbortError') return;
                            console.log('Wikidata nearby query error: ' + err.message);
                        });
                }
                
                function scheduleNearbyQuery() {
                    if (nearbyTimer) {
                        clearTimeout(nearbyTimer);
                    }
                    nearbyTimer = setTimeout(function() {
                        nearbyTimer = null;
                        fetchWikidataNear(map.getCenter());
                    }, 500);
                }
                
                var overpassEndpoints = [
                    'https://overpass-api.de/api/interpreter',
                    'https://maps.vk.com/osm/tools/overpass/api',
                    'https://overpass.kumi.systems/api/interpreter',
                    'https://overpass.private.coffee/api/interpreter'
                ];
                
                function renderAddressPoints(elements) {
                    addressLayer.clearLayers();
                    elements.forEach(function(el) {
                        var lat = (el.type === 'node') ? el.lat : (el.center ? el.center.lat : null);
                        var lon = (el.type === 'node') ? el.lon : (el.center ? el.center.lon : null);
                        if (lat == null || lon == null) return;
                        var tags = el.tags || {};
                        var street = tags['addr:street'] ? tags['addr:street'] : '';
                        var number = tags['addr:housenumber'] ? tags['addr:housenumber'] : '';
                        var label = (street ? street + ' ' : '') + number;
                        var osmUrl = 'https://www.openstreetmap.org/' + el.type + '/' + el.id;
                        
                        var icon = L.divIcon({
                            className: 'addr-point-icon',
                            html: '<div class="addr-label">' + escapeHtml(label) + '</div>',
                            iconSize: null,
                            iconAnchor: [0, 0]
                        });
                        
                        var marker = L.marker([lat, lon], { icon: icon }).addTo(addressLayer);
                        marker.bindTooltip(escapeHtml(label + '<br>' + osmUrl), { direction: 'top', opacity: 0.95 });
                        marker.on('click', function(e) {
                            L.DomEvent.stopPropagation(e);
                            if (window.jsHandler) {
                                window.jsHandler.wikidataPointClickedSlot(osmUrl);
                            }
                        });
                    });
                }
                
                function fetchAddresses() {
                    if (map.getZoom() < 15) {
                        addressLayer.clearLayers();
                        return;
                    }
                    if (addressAbort) {
                        addressAbort.abort();
                    }
                    addressAbort = new AbortController();
                    var signal = addressAbort.signal;
                    
                    var b = map.getBounds();
                    var bbox = [b.getSouth(), b.getWest(), b.getNorth(), b.getEast()].join(',');
                    var query = '[out:json][timeout:25];way["addr:housenumber"](' + bbox +
                        ');relation["addr:housenumber"](' + bbox +
                        '););out center;';
                    queryOverpass(0, query, signal);
                }
                
                function queryOverpass(index, query, signal) {
                    if (index >= overpassEndpoints.length) {
                        console.log('Overpass address query error: all endpoints failed');
                        return;
                    }
                    var url = overpassEndpoints[index];
                    var attemptAbort = new AbortController();
                    var onOuterAbort = function() { attemptAbort.abort(); };
                    signal.addEventListener('abort', onOuterAbort);
                    var timeoutId = setTimeout(function() {
                        attemptAbort.abort();
                    }, 20000);
                    
                    fetch(url, {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/x-www-form-urlencoded',
                            'Accept': 'application/json'
                        },
                        body: 'data=' + encodeURIComponent(query),
                        signal: attemptAbort.signal
                    })
                        .then(function(response) {
                            if (!response.ok) {
                                throw new Error('HTTP ' + response.status);
                            }
                            return response.json();
                        })
                        .then(function(data) {
                            clearTimeout(timeoutId);
                            signal.removeEventListener('abort', onOuterAbort);
                            // Remember the working endpoint: try it first next time.
                            if (index > 0) {
                                var working = overpassEndpoints.splice(index, 1)[0];
                                overpassEndpoints.unshift(working);
                            }
                            renderAddressPoints(data.elements || []);
                        })
                        .catch(function(err) {
                            clearTimeout(timeoutId);
                            signal.removeEventListener('abort', onOuterAbort);
                            if (err.name === 'AbortError') {
                                if (signal.aborted) return; // superseded by a newer query/drag
                                console.log('Overpass query timed out at ' + overpassEndpoints[index]);
                            } else {
                                console.log('Overpass address query error at ' + overpassEndpoints[index] + ': ' + err.message);
                            }
                            queryOverpass(index + 1, query, signal);
                        });
                }
                
                function scheduleAddressQuery() {
                    if (preset !== 'address') return;
                    if (map.getZoom() < 15) {
                        if (addressTimer) {
                            clearTimeout(addressTimer);
                            addressTimer = null;
                        }
                        if (addressAbort) {
                            addressAbort.abort();
                            addressAbort = null;
                        }
                        addressLayer.clearLayers();
                        return;
                    }
                    if (addressTimer) {
                        clearTimeout(addressTimer);
                    }
                    addressTimer = setTimeout(function() {
                        addressTimer = null;
                        fetchAddresses();
                    }, 5000);
                }
                
                function setPreset(newPreset) {
                    preset = newPreset;
                    if (preset === 'address') {
                        if (!map.hasLayer(addressLayer)) {
                            addressLayer.addTo(map);
                        }
                        scheduleAddressQuery();
                    } else {
                        if (addressTimer) {
                            clearTimeout(addressTimer);
                            addressTimer = null;
                        }
                        if (addressAbort) {
                            addressAbort.abort();
                            addressAbort = null;
                        }
                        addressLayer.clearLayers();
                        if (map.hasLayer(addressLayer)) {
                            map.removeLayer(addressLayer);
                        }
                    }
                }
                
                map.on('moveend', function(e) {
                var center = map.getCenter();
                var zoom = map.getZoom();
                if (window.jsHandler) {
                    window.jsHandler.mapMovedSlot(
                        center.lat.toFixed(3),
                        center.lng.toFixed(3),
                        zoom
                    );
                }
                scheduleNearbyQuery();
                scheduleAddressQuery();
            });
            
            </script>
        </body>
        </html>
        """
        return leaflet_html
    
    def add_marker(self, lat=None, lon=None, markerclass="image", nonmoveable=False):
        assert markerclass in ("image", "dest")


        if not lat or not lon:
            self.page().runJavaScript("removeMarkers();")
            js_code = f"addMarker(map.getCenter(),'{markerclass}');"
        else:
            if nonmoveable == False:
                self.page().runJavaScript("removeMarkers();")
                js_code = f"addMarker([{lat}, {lon}],'{markerclass}');"
            elif nonmoveable == True:
                js_code = f"addMarker([{lat}, {lon}],'{markerclass}',false);"

        self.page().runJavaScript(js_code)
        
        js_code = f"setMapView([{lat}, {lon}], 15);"
        self.page().runJavaScript(js_code)

    def set_preset(self, preset):
        """Tell the embedded map which description preset is active.

        The address overlay layer is only shown/queried when the preset
        is 'address' (Building/Address on street tab).
        """
        self.page().runJavaScript(f"setPreset('{preset}');")



class WikidataSearcher(QThread):
    """
    Background thread to search Wikidata without freezing the UI.
    """
    results_found = pyqtSignal(list)
    error_occurred = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.query_text = ""
        self.language = "en"

    def search(self, text):
        self.query_text = text
        self.start()

    def run(self):
        if not self.query_text:
            return

        try:
            # Wikidata API endpoint for entity search
            url = "https://www.wikidata.org/w/api.php"
            params = {
                "action": "wbsearchentities",
                "format": "json",
                "language": self.language,
                "search": self.query_text,
                "limit": 25,
                "type": "item"
            }
            headers = {'User-Agent': USERAGENT}
            
            response = requests.get(url, params=params, headers=headers)
            response.raise_for_status()
            data = response.json()
            
            if 'search' in data:
                self.results_found.emit(data['search'])
            else:
                self.results_found.emit([])
                
        except Exception as e:

            self.error_occurred.emit(str(e))
            
class UploaderWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        self.camera_location_lat = ''
        self.camera_location_lon = ''
        
        self.css_textedit = f"background-color: {YELLOW4FORM}; color: {BLACK4FORM}; placeholder-text-color: {GRAY4FORM};"
        self.initUI()
        
        # Search Logic Setup
        self.depicts = []
        self.place_of_creation = ''
        # Flag: set when "generate + upload" clicked; cleared when upload starts
        # or when generation fails. Prevents start_upload() from running before
        # the background description generation has finished successfully.
        self._upload_after_generation = False

        
        self.file_path = None
        self.preset = 'place'

    def initUI(self):
        self.setWindowTitle('Turbo Wiki Uploader')
        self.resize(900, 600) 
        #self.setGeometry(100, 100, 800, 600)
        self.setMinimumSize(1000, 700)
        self.showMaximized()
        
        menu_bar = self.menuBar()
        file_menu = menu_bar.addMenu("&File")
             
        tutorial_action = QAction("Tutorial", self)
        tutorial_action.triggered.connect(self.show_tutorial)   
        
        exit_action = QAction("&Exit", self)
        exit_action.setShortcut(QKeySequence("Ctrl+Q"))
        exit_action.setStatusTip("Exit the application")
        exit_action.triggered.connect(self.close)
        
        file_menu.addAction(tutorial_action)
        file_menu.addSeparator() # Adds a distinct break line
        file_menu.addAction(exit_action)
        
        main_layout = QHBoxLayout()
        left_layout = QVBoxLayout()
        
        # LEFT HALF

        self.user_input = QLineEdit(self)
        self.user_input.setPlaceholderText('Username')
        left_layout.addWidget(self.user_input)

        self.pass_input = QLineEdit(self)
        self.pass_input.setPlaceholderText('Password')
        self.pass_input.setEchoMode(QLineEdit.EchoMode.Password)
        left_layout.addWidget(self.pass_input)
        self.license_label = QLabel('File will be uploaded under cc-by-4.0 license')
        left_layout.addWidget(self.license_label)
        
        self.file_btn = QPushButton('Select Photo', self)
        self.file_btn.clicked.connect(self.select_file)
        left_layout.addWidget(self.file_btn)

        self.images_layout=QHBoxLayout()
        
        self.image_label = QLabel('▭', self)
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        # Give the label a border to easily see the bounding area
        self.image_label.setStyleSheet("border: 1px dashed #aaa;") 
        self.images_layout.addWidget(self.image_label)
        

        
        left_layout.addLayout(self.images_layout)

        # Map widget
        self.map_widget = MapWidget()
        #self.map_widget.setFixedHeight(400)
        left_layout.addWidget(self.map_widget)
        self.map_widget.jsHandler.coordinatesUpdated.connect(
            self.update_coordinate_in_app
        )
        self.map_widget.jsHandler.mapMoved.connect(self.update_map_link)
        self.map_widget.jsHandler.urlCopied.connect(self.copy_wikidata_url_to_clipboard)
        
        self.labels_layout=QHBoxLayout()
        self.file_label = QLabel('No file selected', self)
        self.labels_layout.addWidget(self.file_label)
        
        self.wikidata_link_label = QLabel('', self)
        self.wikidata_link_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.wikidata_link_label.setOpenExternalLinks(True)
        self.labels_layout.addWidget(self.wikidata_link_label)
        
        # Hyperlink label (Simple text link)
        self.link_label = QLabel('', self)
        self.link_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        # Allows QLabel to automatically open local file URLs in the system viewer
        self.link_label.setOpenExternalLinks(True) 
        self.labels_layout.addWidget(self.link_label)

        left_layout.addLayout(self.labels_layout)


        self.gen_desc_buttons=dict()


        # RIGHT HALF
        right_layout = QVBoxLayout()
        
        # ｔ ａ ｂ   ｏ ｂ ｊ ｅ ｃ ｔ
        tab_preset_place = QWidget()
        layout_preset_place = QVBoxLayout()
        layout_preset_place.addWidget(QLabel("Geographic object: building, street, station"))
        
        self.preset_place_place = WikidataSearchWidget( placeholder_text="Search for depicts...",title="Wikidata entity for place: Street, town, museum, event")
        layout_preset_place.addWidget(self.preset_place_place)
        self.preset_place_depicts = WikidataSearchWidget( placeholder_text="Search for place...",title="Wikidata entities for depicts (optional)")
        layout_preset_place.addWidget(self.preset_place_depicts)
        
        generate_buttons_layout_place=QHBoxLayout()
        self.gen_desc_buttons['preset_place'] = QPushButton('Generate Description: Place', self)
        self.gen_desc_buttons['preset_place'].clicked.connect(self.generate_description)
        generate_buttons_layout_place.addWidget(self.gen_desc_buttons['preset_place'])
                
        self.gen_desc_buttons['preset+upload_place'] = QPushButton('Generate Description: Place and upload', self)
        self.gen_desc_buttons['preset+upload_place'].clicked.connect(self.generate_description_and_upload)
        generate_buttons_layout_place.addWidget(self.gen_desc_buttons['preset+upload_place'])
        layout_preset_place.addLayout(generate_buttons_layout_place)
        tab_preset_place.setLayout(layout_preset_place)


        # ｔ ａ ｂ   ｏ ｂ ｊ ｅ ｃ ｔ   ｉ ｎ   ｌ ｏ ｃ ａ ｔ ｉ ｏ ｎ
        tab_preset_thing = QWidget()
        layout_preset_thing = QVBoxLayout()

        layout_preset_thing.addWidget(QLabel("Name (optional)"))
        self.preset_thing_name = QLineEdit()
        layout_preset_thing.addWidget(self.preset_thing_name)
        self.preset_thing_name.setStyleSheet(self.css_textedit)
        self.preset_thing_depicts = WikidataSearchWidget( placeholder_text="Search for depicts...",title="Depicts (building, apartment building, shop):")
        layout_preset_thing.addWidget(self.preset_thing_depicts)
        self.preset_thing_place = WikidataSearchWidget( placeholder_text="Search for place...",title="Place entity: Street, town, museum, event")
        layout_preset_thing.addWidget(self.preset_thing_place)
        
        generate_buttons_layout_thing=QHBoxLayout()
        self.gen_desc_buttons['preset_thing'] = QPushButton('Generate Description: Object In Place', self)
        self.gen_desc_buttons['preset_thing'].clicked.connect(self.generate_description)
        generate_buttons_layout_thing.addWidget(self.gen_desc_buttons['preset_thing'])
        
        
        self.gen_desc_buttons['preset+upload_thing'] = QPushButton('Generate Description: Object In Place and upload', self)
        self.gen_desc_buttons['preset+upload_thing'].clicked.connect(self.generate_description_and_upload)
        generate_buttons_layout_thing.addWidget(self.gen_desc_buttons['preset+upload_thing'])
        layout_preset_thing.addLayout(generate_buttons_layout_thing)
        tab_preset_thing.setLayout(layout_preset_thing)
        
        
        # ｔ ａ ｂ   ａ ｄ ｄ ｒ ｅ ｓ ｓ
        tab_preset_03 = QWidget()
        layout_preset_03 = QVBoxLayout()
        layout_preset_03h = QHBoxLayout()

        
        self.preset_03_cityid = WikidataSearchWidget( placeholder_text="Search for city...",title="City wikidata entity:")
        layout_preset_03h.addWidget(self.preset_03_cityid)
        self.preset_03_streetid = WikidataSearchWidget( placeholder_text="Search for street...",title="Street wikidata entity:")
        layout_preset_03h.addWidget(self.preset_03_streetid)
        
        self.preset_03_depicts = WikidataSearchWidget( placeholder_text="Search for depicts...",title="Depicts (building, appartment building, shop):")
        layout_preset_03h.addWidget(self.preset_03_depicts)
        layout_preset_03.addLayout(layout_preset_03h)
        
        layout_preset_03.addWidget(QLabel("House number"))
        self.preset_03_housenumber = QLineEdit()
        layout_preset_03.addWidget(self.preset_03_housenumber)
        self.preset_03_housenumber.setStyleSheet(self.css_textedit)
        
        generate_buttons_layout_03h=QHBoxLayout()
        self.gen_desc_buttons['preset_03'] = QPushButton('Generate Description: Building/Address on street', self)
        self.gen_desc_buttons['preset_03'].clicked.connect(self.generate_description)
        generate_buttons_layout_03h.addWidget(self.gen_desc_buttons['preset_03'])
        
        
        self.gen_desc_buttons['preset+upload_03'] = QPushButton('Generate Description: Building/Address on street and upload', self)
        self.gen_desc_buttons['preset+upload_03'].clicked.connect(self.generate_description_and_upload)
        generate_buttons_layout_03h.addWidget(self.gen_desc_buttons['preset+upload_03'])
        layout_preset_03.addLayout(generate_buttons_layout_03h)        
        tab_preset_03.setLayout(layout_preset_03)


        # ｔ ａ ｂ   ａ ｕ ｔ ｏ ｍ ｏ ｂ ｉ ｌ ｅ
        tab_preset_automobile = QWidget()
        layout_preset_automobile = QVBoxLayout()
        layout_preset_automobileh = QHBoxLayout()
        layout_preset_automobileh2 = QHBoxLayout()

        layout_preset_automobile.addWidget(QLabel("Automobile on street or in museum."))
        self.preset_automobile_cityid = WikidataSearchWidget( placeholder_text="Search for city...",title="City wikidata entity:")
        layout_preset_automobileh.addWidget(self.preset_automobile_cityid)
        self.preset_automobile_place = WikidataSearchWidget( placeholder_text="Search for street...",title="Street or place wikidata entity:")
        layout_preset_automobileh.addWidget(self.preset_automobile_place)
        layout_preset_automobile.addLayout(layout_preset_automobileh)
        
        self.preset_automobile_model = WikidataSearchWidget( placeholder_text="Search for automobile model...",title="Automobile model")
        layout_preset_automobileh2.addWidget(self.preset_automobile_model)
        
        
        self.preset_automobile_depicts = WikidataSearchWidget( placeholder_text="Search for depicts...",title="Depicts (building, appartment building, shop):")
        layout_preset_automobileh2.addWidget(self.preset_automobile_depicts)
        layout_preset_automobile.addLayout(layout_preset_automobileh)
        layout_preset_automobile.addLayout(layout_preset_automobileh2)
        
        layout_preset_automobile.addWidget(QLabel("Registration plate (optional)"))
        self.preset_automobile_registration = QLineEdit()
        layout_preset_automobile.addWidget(self.preset_automobile_registration)
        self.preset_automobile_registration.setStyleSheet(self.css_textedit)
        
        generate_buttons_layout_automobile=QHBoxLayout()
        self.gen_desc_buttons['preset_automobile'] = QPushButton('Generate Description: Automobile', self)
        self.gen_desc_buttons['preset_automobile'].clicked.connect(self.generate_description)
        generate_buttons_layout_automobile.addWidget(self.gen_desc_buttons['preset_automobile'])
        
        self.gen_desc_buttons['preset+upload_automobile'] = QPushButton('Generate Description: Automobile and upload', self)
        self.gen_desc_buttons['preset+upload_automobile'].clicked.connect(self.generate_description_and_upload)
        generate_buttons_layout_automobile.addWidget(self.gen_desc_buttons['preset+upload_automobile'])
        layout_preset_automobile.addLayout(generate_buttons_layout_automobile)
        tab_preset_automobile.setLayout(layout_preset_automobile)

        # ｔ ａ ｂ   ｔ ｒ ａ ｉ ｎ
        tab_preset_train = QWidget()
        layout_preset_train = QVBoxLayout()
        layout_preset_trainh = QHBoxLayout()
        layout_preset_trainh2 = QHBoxLayout()

        layout_preset_train.addWidget(QLabel("Train, locomotive"))
        self.preset_train_place = WikidataSearchWidget( placeholder_text="Search for station...",title="Station or place wikidata entity:")
        layout_preset_trainh.addWidget(self.preset_train_place)
        layout_preset_train.addLayout(layout_preset_trainh)
        
        self.preset_train_model = WikidataSearchWidget( placeholder_text="Search for locomotive or train model...",title="Train model")
        layout_preset_trainh2.addWidget(self.preset_train_model)
        
        
        self.preset_train_depicts = WikidataSearchWidget( placeholder_text="Search for depicts...",title="Depicts (building, appartment building, shop):")
        layout_preset_trainh2.addWidget(self.preset_train_depicts)
        layout_preset_train.addLayout(layout_preset_trainh)
        layout_preset_train.addLayout(layout_preset_trainh2)
        
        layout_preset_train.addWidget(QLabel("Identification string (label on locomovive)"))
        self.preset_train_identification = QLineEdit()
        layout_preset_train.addWidget(self.preset_train_identification)
        self.preset_train_identification.setStyleSheet(self.css_textedit)
        
        generate_buttons_layout_train=QHBoxLayout()
        self.gen_desc_buttons['preset_train'] = QPushButton('Generate Description: train', self)
        self.gen_desc_buttons['preset_train'].clicked.connect(self.generate_description)
        generate_buttons_layout_train.addWidget(self.gen_desc_buttons['preset_train'])
        
        self.gen_desc_buttons['preset+upload_train'] = QPushButton('Generate Description: train and upload', self)
        self.gen_desc_buttons['preset+upload_train'].clicked.connect(self.generate_description_and_upload)
        generate_buttons_layout_train.addWidget(self.gen_desc_buttons['preset+upload_train'])
        layout_preset_train.addLayout(generate_buttons_layout_train)
        tab_preset_train.setLayout(layout_preset_train)

        #ｔ ａ ｂ   ｂ ｕ ｓ
        
        tab_preset_bus = QWidget()
        layout_preset_bus = QVBoxLayout()
        layout_preset_bush = QHBoxLayout()
        layout_preset_bush2 = QHBoxLayout()

        layout_preset_bus.addWidget(QLabel("Bus"))
        
        self.preset_bus_city = WikidataSearchWidget(placeholder_text="Search for city...",title="City wikidata entity:")
        layout_preset_bush.addWidget(self.preset_bus_city)
        
        self.preset_bus_place = WikidataSearchWidget(placeholder_text="Search for street...",title="Street or place wikidata entity:")
        layout_preset_bush.addWidget(self.preset_bus_place)
        layout_preset_bus.addLayout(layout_preset_bush)
        
        self.preset_bus_model = WikidataSearchWidget(placeholder_text="Search for bus model...",title="Bus model")
        layout_preset_bush2.addWidget(self.preset_bus_model)
        
        
        self.preset_bus_depicts = WikidataSearchWidget(placeholder_text="Search for depicts...",title="Depicts (building, shop):")
        layout_preset_bush2.addWidget(self.preset_bus_depicts)
        layout_preset_bus.addLayout(layout_preset_bush)
        layout_preset_bus.addLayout(layout_preset_bush2)
        
        numbers_bus_layout=QHBoxLayout()
        numbers_bus_layout.addWidget(QLabel("Identification string (Vehicle number or registration plate)"))
        self.preset_bus_identification = QLineEdit()
        numbers_bus_layout.addWidget(self.preset_bus_identification)
        self.preset_bus_identification.setStyleSheet(self.css_textedit)
        
        numbers_bus_layout.addWidget(QLabel("Number (optional, for category number ### on buses)"))
        self.preset_bus_number = QLineEdit()
        numbers_bus_layout.addWidget(self.preset_bus_number)
        self.preset_bus_number.setStyleSheet(self.css_textedit)
        
        numbers_bus_layout.addWidget(QLabel("Route (optional)"))
        self.preset_bus_route = QLineEdit()
        numbers_bus_layout.addWidget(self.preset_bus_route)
        self.preset_bus_route.setStyleSheet(self.css_textedit)
        
        layout_preset_bus.addLayout(numbers_bus_layout)
                        
        generate_buttons_layout_bus=QHBoxLayout()
        self.gen_desc_buttons['preset_bus'] = QPushButton('Generate Description: bus', self)
        self.gen_desc_buttons['preset_bus'].clicked.connect(self.generate_description)
        generate_buttons_layout_bus.addWidget(self.gen_desc_buttons['preset_bus'])
        
        self.gen_desc_buttons['preset+upload_bus'] = QPushButton('Generate Description: bus and upload', self)
        self.gen_desc_buttons['preset+upload_bus'].clicked.connect(self.generate_description_and_upload)
        generate_buttons_layout_bus.addWidget(self.gen_desc_buttons['preset+upload_bus'])
        layout_preset_bus.addLayout(generate_buttons_layout_bus)
        tab_preset_bus.setLayout(layout_preset_bus)

        #ｔrolleybus   ｂ ｕ ｓ
        
        tab_preset_trolleybus = QWidget()
        layout_preset_trolleybus = QVBoxLayout()
        layout_preset_trolleybush = QHBoxLayout()
        layout_preset_trolleybush2 = QHBoxLayout()

        layout_preset_trolleybus.addWidget(QLabel("Trolleybus"))
        
        self.preset_trolleybus_city = WikidataSearchWidget(placeholder_text="Search for city...",title="City wikidata entity:")
        layout_preset_trolleybush.addWidget(self.preset_trolleybus_city)
        
        self.preset_trolleybus_place = WikidataSearchWidget(placeholder_text="Search for street...",title="Street or place wikidata entity:")
        layout_preset_trolleybush.addWidget(self.preset_trolleybus_place)
        layout_preset_trolleybus.addLayout(layout_preset_trolleybush)
        
        self.preset_trolleybus_model = WikidataSearchWidget(placeholder_text="Search for trolleybus model...",title="Trolleybus model")
        layout_preset_trolleybush2.addWidget(self.preset_trolleybus_model)
        
        
        self.preset_trolleybus_depicts = WikidataSearchWidget(placeholder_text="Search for depicts...",title="Depicts (building, shop):")
        layout_preset_trolleybush2.addWidget(self.preset_trolleybus_depicts)
        layout_preset_trolleybus.addLayout(layout_preset_trolleybush)
        layout_preset_trolleybus.addLayout(layout_preset_trolleybush2)
        
        layout_preset_trolleybus.addWidget(QLabel("Identification string (Vehicle number or registration plate)"))
        self.preset_trolleybus_identification = QLineEdit()
        layout_preset_trolleybus.addWidget(self.preset_trolleybus_identification)
        self.preset_trolleybus_identification.setStyleSheet(self.css_textedit)
        
        layout_preset_trolleybus.addWidget(QLabel("Number (optional, for category number ### on trolleybuses)"))
        self.preset_trolleybus_number = QLineEdit()
        layout_preset_trolleybus.addWidget(self.preset_trolleybus_number)
        self.preset_trolleybus_number.setStyleSheet(self.css_textedit)
        
        layout_preset_trolleybus.addWidget(QLabel("Route (optional)"))
        self.preset_trolleybus_route = QLineEdit()
        layout_preset_trolleybus.addWidget(self.preset_trolleybus_route)
        self.preset_trolleybus_route.setStyleSheet(self.css_textedit)
                        
        generate_buttons_layout_trolleybus=QHBoxLayout()
        self.gen_desc_buttons['preset_trolleybus'] = QPushButton('Generate Description: trolleybus', self)
        self.gen_desc_buttons['preset_trolleybus'].clicked.connect(self.generate_description)
        generate_buttons_layout_trolleybus.addWidget(self.gen_desc_buttons['preset_trolleybus'])
        
        self.gen_desc_buttons['preset+upload_trolleybus'] = QPushButton('Generate Description: trolleybus and upload', self)
        self.gen_desc_buttons['preset+upload_trolleybus'].clicked.connect(self.generate_description_and_upload)
        generate_buttons_layout_trolleybus.addWidget(self.gen_desc_buttons['preset+upload_trolleybus'])
        layout_preset_trolleybus.addLayout(generate_buttons_layout_trolleybus)
        tab_preset_trolleybus.setLayout(layout_preset_trolleybus)
                
                
                                
        # tab group
        self.label_preset_select = QLabel("Preset:")
        right_layout.addWidget(self.label_preset_select)
        self.tab_presets = QTabWidget()
        self.tab_presets.addTab(tab_preset_place, "Geographic object")
        self.tab_presets.addTab(tab_preset_thing, "Object in place")
        self.tab_presets.addTab(tab_preset_03, "Building/Address on street")
        self.tab_presets.addTab(tab_preset_automobile, "Automobile")
        self.tab_presets.addTab(tab_preset_bus, "Bus")
        self.tab_presets.addTab(tab_preset_trolleybus, "Trolleybus")
        self.tab_presets.addTab(tab_preset_train, "Train")

        #self.tab_presets.addTab(tab_preset_tram, "Tram)
        self.tab_presets.setCurrentIndex(0)
        self.tab_presets.currentChanged.connect(self.on_preset_tab_change)
        self.tab_presets.setStyleSheet(
            """
            QTabWidget::pane { /* The tab widget frame */
                border: 2px solid black;
                position: absolute;
                top: -0.5em;
            }
            QTabBar::tab {
                background: lightgray;
                border: 1px solid black;
                padding: 5px;
            }
            QTabBar::tab:selected {
                background: white;
            }
        """
        )
        
        right_layout.addWidget(self.tab_presets)
        
        layout_filename_and_desc=QHBoxLayout()
        layout_filename=QVBoxLayout()

        layout_filename.addWidget(QLabel("File name on Wikimedia Commons:"))
        self.filename_input = QLineEdit(self)
        self.filename_input.setPlaceholderText('Wikimedia Commons file name')
        self.filename_input.setStyleSheet(self.css_textedit)
        layout_filename.addWidget(self.filename_input)
        
        layout_filename_and_desc.addLayout(layout_filename)
        
        layout_description = QVBoxLayout()
        layout_description.addWidget(QLabel("English Description for SDC:"))
        self.desc_input = QTextEdit(self)
        self.desc_input.setPlaceholderText('Description for SDC')
        self.desc_input.setMaximumHeight(100)
        self.desc_input.setStyleSheet(self.css_textedit)
        layout_description.addWidget(self.desc_input)
        layout_filename_and_desc.addLayout(layout_description)
        
        right_layout.addLayout(layout_filename_and_desc)

        right_layout.addWidget(QLabel("Wikitext for file"))
        self.large_desc_output = QTextEdit(self)
        self.large_desc_output.setStyleSheet(self.css_textedit)
        self.large_desc_output.setPlaceholderText('Wikitext for file')
        # Size for 20 lines
        font_metrics = self.large_desc_output.fontMetrics()
        self.large_desc_output.setMinimumHeight(font_metrics.lineSpacing() * 10)
        right_layout.addWidget(self.large_desc_output)
        
        
        self.upload_btn = QPushButton('Upload', self)
        self.upload_btn.clicked.connect(self.start_upload)
        self.upload_btn.setEnabled(False)
        right_layout.addWidget(self.upload_btn)
        
        
        self.log_output = QTextBrowser(self)
        self.log_output.setOpenExternalLinks(True)
        self.log_output.setReadOnly(True)
        right_layout.addWidget(self.log_output)

        
        right_layout.addStretch()


        main_layout.addLayout(left_layout)
        main_layout.addLayout(right_layout)
        central_widget = QWidget()
        central_widget.setLayout(main_layout)
        self.setCentralWidget(central_widget)
                
        self.load_credentials()
        
    @pyqtSlot(str, str)
    def update_coordinate_in_app(self, lat, lon):   
        self.camera_location_lat=lat
        self.camera_location_lon=lon

    def desc_buttons_disable(self):

        for button in self.gen_desc_buttons.values():
            button.setEnabled(False)
        
        self.upload_btn.setEnabled(False)

    def on_generation_finish(self):
        for button in self.gen_desc_buttons.values():
            button.setEnabled(True)
        self.upload_btn.setEnabled(True)
        # If the thread finished without a successful generation
        # (description_generated was never delivered), cancel any pending
        # auto-upload so a later manual "Generate" won't surprise-upload.
        self._upload_after_generation = False
        QApplication.restoreOverrideCursor()
                        
    def show_tutorial(self):
        self.wizard = TutorialWizard()
        self.wizard.show() #exec for modal, show for non-modal
        
    def update_map_link(self, lat, lon, zoom):
        """Update the link label with Wikishootme URL when map moves."""
        url = f"https://wikishootme.toolforge.org/#lat={lat}&lng={lon}&zoom={zoom}&layers=wikidata_image,wikidata_no_image"
        url_geohack=f"https://geohack.toolforge.org/geohack.php?language=en&params={lat};{lon}_scale:1000"
        # Update the link label with the new URL
        self.wikidata_link_label.setText(f'<a href="{url}" style="color: #0066cc; text-decoration: underline;">Wikishootme</a> <a href="{url_geohack}" style="color: #0066cc; text-decoration: underline;">Geohack</a>')
        

    def copy_wikidata_url_to_clipboard(self, url):
        """Copies a Wikidata entity URL to the system clipboard when a map point is clicked."""
        QApplication.clipboard().setText(url)
        safe_url = html.escape(url)
        self.log_output.append(f'Copied to clipboard: <a href="{safe_url}">{url}</a>')
            
    def on_preset_tab_change(self, index):
        if index==0:
            self.preset = 'place'
        if index==1:
            self.preset = 'thing_in_place'
        if index==2:
            self.preset = 'address'
        if index==3:
            self.preset = 'automobile'  
        if index==4:
            self.preset = 'bus'
        if index==5:
            self.preset = 'trolleybus'    
        if index==6:
            self.preset = 'train'
        self.map_widget.set_preset(self.preset)      
        
    def unload_file(self):
        self.image_label.setText('File not load')
        self.file_path = ''
        self.file_label.setText('')
        
    def select_file(self):
        settings = QSettings(ORG_NAME, APP_NAME)
        saved_file_dir = settings.value("file_dir", ".") # Default to dot   
        fname, _ = QFileDialog.getOpenFileName(self, 'Open file', saved_file_dir, "Image files (*.jpg *.jpeg *.png)")
        if fname:
            
            settings.setValue("file_dir",  os.path.dirname(fname))
        
            self.file_path = fname
            self.file_label.setText(fname.split('/')[-1])

            # Auto-suggest filename
            #if not self.filename_input.text():
            #    self.filename_input.setText(fname.split('/')[-1])
            # If a file was selected, display it
        
            pixmap = QPixmap(self.file_path)    
            scaled_pixmap = pixmap.scaled(
                500, 
                500, 
                Qt.AspectRatioMode.KeepAspectRatio, 
                Qt.TransformationMode.SmoothTransformation
            )
            
            self.image_label.setPixmap(scaled_pixmap)
            file_url = QUrl.fromLocalFile(self.file_path).toString()
            self.link_label.setText(f'<a href="{file_url}" style="color: #0066cc; text-decoration: underline;">Open original image in system viewer</a>')
            self.map_widget.add_marker(lat=None, lon=None, markerclass="image")
            self.upload_btn.setEnabled(False)
            
            exif_helper = ExifReader()
            exifdata = exif_helper.get_exif_data(self.file_path)
            if exifdata['lon'] is None or exifdata['lat'] is None:
                #self.desc_thread.log_signal.emit(f"Error: please set camera location coordinates")
                pass
            else:
                self.update_coordinate_in_app(exifdata['lat'],exifdata['lon'])
                self.map_widget.add_marker(lat=exifdata['lat'], lon=exifdata['lon'], markerclass="image")
    
    def presets_fields_as_dict(self) -> dict:
        fields={}
        fields['place_place']=self.preset_place_place.get_selected_qids()
        fields['place_depicts']=self.preset_place_depicts.get_selected_qids()
        
        fields['thing_name']=self.preset_thing_name.text()
        fields['thing_place']=self.preset_thing_place.get_selected_qids()
        fields['thing_depicts']=self.preset_thing_depicts.get_selected_qids()        
        
        fields['address_city']=self.preset_03_cityid.get_selected_qids()
        fields['address_street']=self.preset_03_streetid.get_selected_qids()
        fields['address_depicts']=self.preset_03_depicts.get_selected_qids()
        fields['address_housenumber']=self.preset_03_housenumber.text()
        fields['automobile_city']=self.preset_automobile_cityid.get_selected_qids()
        fields['automobile_place']=self.preset_automobile_place.get_selected_qids()
        fields['automobile_depicts']=self.preset_automobile_depicts.get_selected_qids()
        fields['automobile_model']=self.preset_automobile_model.get_selected_qids()
        fields['automobile_registration']=self.preset_automobile_registration.text()
        
        fields['train_place']=self.preset_train_place.get_selected_qids()
        fields['train_depicts']=self.preset_train_depicts.get_selected_qids()
        fields['train_model']=self.preset_train_model.get_selected_qids()
        fields['train_identification']=self.preset_train_identification.text()
        
        fields['bus_place']=self.preset_bus_place.get_selected_qids()
        fields['bus_city']=self.preset_bus_city.get_selected_qids()
        fields['bus_depicts']=self.preset_bus_depicts.get_selected_qids()
        fields['bus_model']=self.preset_bus_model.get_selected_qids()
        fields['bus_identification']=self.preset_bus_identification.text()
        fields['bus_number']=self.preset_bus_number.text()
        fields['bus_route']=self.preset_bus_route.text()                
        
        fields['trolleybus_place']=self.preset_trolleybus_place.get_selected_qids()
        fields['trolleybus_city']=self.preset_trolleybus_city.get_selected_qids()
        fields['trolleybus_depicts']=self.preset_trolleybus_depicts.get_selected_qids()
        fields['trolleybus_model']=self.preset_trolleybus_model.get_selected_qids()
        fields['trolleybus_identification']=self.preset_trolleybus_identification.text()
        fields['trolleybus_number']=self.preset_trolleybus_number.text()
        fields['trolleybus_route']=self.preset_trolleybus_route.text()   
                
        return fields
    def generate_description_and_upload(self):
        self._upload_after_generation = True
        if not self.generate_description():
            # Generation didn't even start (invalid input): don't schedule upload
            self._upload_after_generation = False
    def generate_description(self):
        self.upload_btn.setEnabled(False)
        is_invalid_input = False
        if not self.file_path:
            QMessageBox.warning(self, "Error", "Please select a photo first.")
            is_invalid_input = True

        username = self.user_input.text()

        if self.user_input.text() == '':
            QMessageBox.warning(self, "Error", "Please enter a username first.")
            is_invalid_input = True

            
        if is_invalid_input:
            return False
        # Disable the button to prevent multiple concurrent generations
        self.desc_buttons_disable()

        
        # Start the animation
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        self.log_output.append("Generating description...")

        # Initialize the background thread
        self.desc_thread = DescriptionGenerationThread(self.file_path, 
        username,[],
        [],
        USERAGENT,
        preset=self.preset,
        preset_fields = self.presets_fields_as_dict(),
        camera_location_lat=self.camera_location_lat,
        camera_location_lon=self.camera_location_lon,
        )
        
        # Connect the worker signals to UI updater slots
        self.desc_thread.description_generated.connect(self.on_description_ready)
        self.desc_thread.log_signal.connect(self.log_output.append)
        
        # Re-enable the button when the thread finishes execution
        self.desc_thread.finished.connect(self.on_generation_finish)
        
        # Launch the thread
        self.desc_thread.start()
        return True
        

    def on_description_ready(self, description_dict):
        """
        Receives the text from the background thread 
        and updates the text fields on the main thread safely.
        """
        self.filename_input.setText('name')
        self.desc_input.setText(description_dict['short_description'])
        self.filename_input.setText(description_dict['commons_filename'])
        
        # This writes the transferred text into your large QTextEdit
        self.large_desc_output.setText(description_dict['description'])
        self.log_output.append("Template generated successfully.")
        self.depicts = description_dict['depicts']
        self.place_of_creation = description_dict['place_of_creation']
        self.upload_btn.setEnabled(True)
        
        # If the "generate + upload" button was used, start the upload now.
        # This runs only on success, AFTER all fields are populated:
        # delayed here so start_upload() begins only after generation ends.
        if self._upload_after_generation:
            self._upload_after_generation = False
            self.start_upload()
        
        

    def save_credentials(self):
        """Saves credentials when the button is clicked."""
        # read to memory from fields
        username = self.user_input.text()
        password = self.pass_input.text()

        # 1. Save username to QSettings (Plain Text Config)
        from PyQt6.QtCore import QSettings
        settings = QSettings(ORG_NAME, APP_NAME)
        settings.setValue("username", username)

        # 2. Save password securely to System Keychain via keyring
        if username and password:
            keyring.set_password(APP_NAME, username, password)
            self.log_output.append("Credentials saved successfully.")
    
    def load_credentials(self):
        """Loads saved credentials into the input fields."""
        # 1. Load username from QSettings
        from PyQt6.QtCore import QSettings
        settings = QSettings(ORG_NAME, APP_NAME)
        saved_username = settings.value("username", "") # Default to empty string
        self.user_input.setText(saved_username)

        # 2. Load password from System Keychain
        if saved_username:
            saved_password = keyring.get_password(APP_NAME, saved_username)
            if saved_password:
                self.pass_input.setText(saved_password)            

    def start_upload(self):
        username = self.user_input.text()
        password = self.pass_input.text()
        target_name = self.filename_input.text()
        

        
        self.save_credentials()

        if not (username and password and self.file_path and target_name):
            QMessageBox.warning(self, "Error", "Please fill in username, password, and generate description.")
            QMessageBox.warning(self, "notice", f"{username=} {password=} {self.file_path=} {target_name=}")
            return
        if self.large_desc_output.toPlainText().strip()=='':
            QMessageBox.warning(self, "Error", "Please generate description frist")

        self.upload_btn.setEnabled(False)
        self.log_output.append("Starting process...")

        self.thread = UploadThread(username, password, self.file_path, target_name, self.desc_input.toPlainText(),self.large_desc_output.toPlainText(),self.depicts,self.place_of_creation)
        self.thread.log_signal.connect(self.log_output.append)
        self.thread.finished_signal.connect(self.on_finished)
        self.thread.start()

    def on_finished(self, success):
        self.upload_btn.setEnabled(False) #prevent from click upload second time
        if success:
            self.unload_file()
        
        else:
            pass
            QMessageBox.critical(self, "Failed", "An error occurred. Check the log.")






if __name__ == '__main__':
    def resource_path(relative_path):
        base_path = getattr(sys, '_MEIPASS', os.path.abspath("."))
        return os.path.join(base_path, relative_path)

    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(resource_path("icon.ico")))
    window = UploaderWindow()
    window.setWindowIcon(QIcon(resource_path("icon.ico")))
    settings = QSettings(ORG_NAME, APP_NAME)
    is_first_run = settings.value("first_run", True, type=bool)
    window.show()
    # Show tutorial on first run after window is drawn
    if is_first_run:
        # Mark as not first run to prevent showing again
        settings.setValue("first_run", False)
        # Use QTimer to show tutorial after main window display
        QTimer.singleShot(100, window.show_tutorial)  # 100ms delay
    sys.exit(app.exec())
