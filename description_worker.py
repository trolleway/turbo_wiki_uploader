
from PyQt6.QtCore import QThread, pyqtSignal
from exif_helper import ExifReader
import os
import re

import requests
from string import Template


class DescriptionGenerationThread(QThread):
    """
    Background thread to extract EXIF and generate 
    the Wikitext template without freezing the UI.
    """
    description_generated = pyqtSignal(dict)
    log_signal = pyqtSignal(str)




    def __init__(self, file_path, username,wikidata_ids,location_wikidata_ids,USERAGENT,preset='place',preset_fields={},camera_location_lat=None,camera_location_lon=None):
        super().__init__()
        self.file_path = file_path
        self.username = username
        self.wikidata_ids=wikidata_ids
        self.location_wikidata_ids=location_wikidata_ids
        self.USERAGENT = USERAGENT
        self.preset = preset
        self.preset_fields = preset_fields
        self.camera_location_lat=camera_location_lat
        self.camera_location_lon=camera_location_lon

    def normalize_spaces(self,text: str) -> str:
        # Replaces two or more literal spaces with a single space
        return re.sub(r" {2,}", " ", text)

    def get_wikidata_object(self,entity_id):
        """Retrieves both labels and claims for a given Wikidata ID.

        Args:
            entity_id (str): The Wikidata ID (e.g., 'Q42').

        Returns:
            dict: A dictionary containing 'labels', 'claims', or 'error'.
        """
        url = "https://www.wikidata.org/w/api.php"

        # Requested both 'labels' and 'claims' separated by a pipe
        params = {
            "action": "wbgetentities",
            "ids": entity_id,
            "props": "labels|claims|sitelinks",
            "format": "json",
        }

        headers = {"User-Agent": self.USERAGENT}

        try:
            response = requests.get(url, params=params, headers=headers)
            response.raise_for_status()
            data = response.json()

            entity = data.get("entities", {}).get(entity_id, {})

            if "missing" in entity:
                return {"error": f"Entity '{entity_id}' not found"}

            # Extract and format labels (all languages)
            return entity

        except requests.exceptions.RequestException as e:
            return {"error": f"API Request failed: {e}"}

    def wdobj_category(self,wdobj):

        if 'commonswiki' in wdobj.get('sitelinks',{}):
            if 'ategory:' in wdobj['sitelinks']['commonswiki']['title']:
                return wdobj['sitelinks']['commonswiki']['title']
        if 'P373' in wdobj.get('claims',{}):
            return 'Category:'+wdobj['claims']['P373'][0]['mainsnak']['datavalue']['value']
        return ''
    
    def check_wdobj_have_adm_loc(self,wdobj):
        if 'P131' not in wdobj.get('claims',{}):
            id=wdobj_dict['id']
            self.log_signal.emit(f'''Error: please set P131 for <a href="https://www.wikidata.org/wiki/{id}">https://www.wikidata.org/wiki/{id}</a>''')
            return False

    def check_wdobj_have_labels(self,wdobj_dict):
        if 'en' not in wdobj_dict['labels']:
            id=wdobj_dict['id']
            self.log_signal.emit(f'''Error: please set English label for <a href="https://www.wikidata.org/wiki/{id}">https://www.wikidata.org/wiki/{id}</a>''')
            return False
        

    def run(self):
        from datetime import datetime
        try:
            if not self.file_path:
                return
            description_failed = False

            # descriptions presets
            # now all presets implemented in this method, to make more simple code
            
            self.log_signal.emit(self.preset)
            
            exif_helper = ExifReader()
            exifdata = exif_helper.get_exif_data(self.file_path)
            try:
                timestamp = exifdata['dt_iso']
                timestamp2 = datetime.fromisoformat(timestamp).strftime('%Y%m%d_%H%M%S')
                dateyyyymmdd = datetime.fromisoformat(timestamp).strftime('%Y-%m-%d')
            except:
                self.log_signal.emit(f"Error: while reading datetime. The image must have datetime in EXIF")
            ext = os.path.splitext(self.file_path)[1]
            export_depicts = list()
            wdobj_dict = dict()
            
            if self.preset=='place':
                categories=list()
                categories_text=''

                
                place_wdobj = self.get_wikidata_object(self.preset_fields.get('place_place','')[0])
                
                                

                if self.check_wdobj_have_adm_loc(place_wdobj) == False: description_failed = True
                if self.check_wdobj_have_labels(place_wdobj) == False: description_failed = True
                #if self.check_wdobj_have_labels(depicts_wdobj) == False: description_failed = True                
                
                                
                export_depicts.append(place_wdobj['id'])
                categories.append(self.wdobj_category(place_wdobj) )
                
                for wdid in self.preset_fields.get('place_depicts',[]):
                    wdobj=self.get_wikidata_object(wdid)
                    category = self.get_category_for_object_in_location(wdobj,place_wdobj)
                    if category is None:
                        category = self.wdobj_category(wdobj)
                    
                    export_depicts.append(wdobj['id'])    
                    
                    self.log_signal.emit(category)
                    if category is not None:
                        if 'Category:' not in category:
                            category = 'Category:'+category
                        categories.append(category)

                

                categories = [x for x in categories if x is not None]
                categories = [f"[[{item}]]\n" for item in categories]
                categories = list(set(categories))
                
                if len(categories)>0:
                    categories_text="\n".join(categories)  
                

                ls=list()
                for wikidata_id in self.preset_fields.get('thing_depicts'):
                    wdobj_dict[wikidata_id]=self.get_wikidata_object(wikidata_id)
                    if self.check_wdobj_have_labels(wdobj_dict[wikidata_id]) == False: description_failed = True
                    ls.append(wdobj_dict[wikidata_id]['labels']['en']['value'])
                
                objectname = place_wdobj['labels']['en']['value']
                commons_filename = f"{objectname} {timestamp2}{ext}"
                short_description = objectname        
                commons_filename = commons_filename.strip()
                
                export_place_of_creation_wdid = place_wdobj['id']


            
            elif self.preset=='thing_in_place':
                categories=list()
                categories_text=''

                
                place_wdobj = self.get_wikidata_object(self.preset_fields.get('thing_place','')[0])
                #depicts_wdobj = self.get_wikidata_object(self.preset_fields.get('thing_depicts','')[0])
                                

                if self.check_wdobj_have_adm_loc(place_wdobj) == False: description_failed = True
                if self.check_wdobj_have_labels(place_wdobj) == False: description_failed = True
                #if self.check_wdobj_have_labels(depicts_wdobj) == False: description_failed = True                
                if description_failed:
                    return
                                
                
                categories.append(self.wdobj_category(place_wdobj) )
                
                for wdid in self.preset_fields.get('thing_depicts'):
                    wdobj=self.get_wikidata_object(wdid)
                    category = self.get_category_for_object_in_location(wdobj,place_wdobj)
                    if category is None:
                        category = self.wdobj_category(wdobj)
                    
                    export_depicts.append(wdobj['id'])    
                    
                    self.log_signal.emit(category)
                    if category is not None:
                        if 'Category:' not in category:
                            category = 'Category:'+category
                        categories.append(category)
                        category_for_location_needed = False
                

                categories = [x for x in categories if x is not None]
                categories = [f"[[{item}]]\n" for item in categories]
                categories = list(set(categories))
                
                if len(categories)>0:
                    categories_text="\n".join(categories)  
                
                objectname = self.preset_fields.get('thing_name','')
                ls=list()
                for wikidata_id in self.preset_fields.get('thing_depicts'):
                    wdobj_dict[wikidata_id]=self.get_wikidata_object(wikidata_id)
                    if self.check_wdobj_have_labels(wdobj_dict[wikidata_id]) == False: description_failed = True
                    ls.append(wdobj_dict[wikidata_id]['labels']['en']['value'])
                        
                if place_wdobj['labels']['en']['value'] in ls:
                    locname=''
                else:
                    locname=place_wdobj['labels']['en']['value']

                if objectname != '':
                    commons_filename = f"{locname} {objectname} {timestamp2}{ext}"
                    short_description = objectname + ' ' + locname
                else:
                    commons_filename = f"{locname} {ls[0]} {timestamp2}{ext}"
                    short_description = ' '.join(ls) + ' ' + locname
                commons_filename = commons_filename.strip()

                export_place_of_creation_wdid = place_wdobj['id']
            


            
            
               

            elif self.preset=='address':  # noqa: SIM114 что за нога?
            
                #categories
                categories=list()
                categories_text=''
                housenumber = self.preset_fields.get('address_housenumber','')

                
                city_wdobj = self.get_wikidata_object(self.preset_fields.get('address_city','')[0])
                street_wdobj = self.get_wikidata_object(self.preset_fields.get('address_street','')[0])
                #TODO assert street_wdobj has administrative location
                if self.check_wdobj_have_adm_loc(city_wdobj) == False: description_failed = True
                if self.check_wdobj_have_adm_loc(street_wdobj) == False: description_failed = True
                
                categories.append(self.wdobj_category(street_wdobj) )
                #categories.append(f'Category:{housenumber} (house number)' )

                
                for wdid in self.preset_fields.get('address_depicts'):
                    wdobj=self.get_wikidata_object(wdid)
                    #categories.append(self.wdobj_category(wdobj))
                    category = self.get_category_for_object_in_location(wdobj,street_wdobj)
                    if category is None:
                        category = self.wdobj_category(wdobj)
                    
                    export_depicts.append(wdobj['id'])    
                    
                    self.log_signal.emit(category)
                    if category is not None:
                        if 'Category:' not in category:
                            category = 'Category:'+category
                        categories.append(category)
                        category_for_location_needed = False

                categories = [x for x in categories if x is not None]
                categories = [f"[[{item}]]\n" for item in categories]
                categories = list(set(categories))
                
                if len(categories)>0:
                    categories_text="\n".join(categories)  
                    
                cityname = city_wdobj['labels']['en']['value']
                streetname = street_wdobj['labels']['en']['value']
                
                commons_filename = f"{cityname} {streetname} {housenumber} {timestamp2}{ext}"
                short_description = f"{cityname} {streetname} {housenumber}"
                export_place_of_creation_wdid = street_wdobj['id']


            elif self.preset=='automobile':
            
                #categories
                categories=list()
                categories_text=''

                
                city_wdobj = self.get_wikidata_object(self.preset_fields.get('automobile_city','')[0])
                place_wdobj = self.get_wikidata_object(self.preset_fields.get('automobile_place','')[0])
                model_wdobj = self.get_wikidata_object(self.preset_fields.get('automobile_model','')[0])
                                
                if self.check_wdobj_have_adm_loc(city_wdobj) == False: description_failed = True
                if self.check_wdobj_have_adm_loc(place_wdobj) == False: description_failed = True
                if self.check_wdobj_have_labels(place_wdobj) == False: description_failed = True
                if self.check_wdobj_have_labels(city_wdobj) == False: description_failed = True
                if self.check_wdobj_have_labels(model_wdobj) == False: description_failed = True                
                
                                
                
                categories.append(self.wdobj_category(place_wdobj) )
                
                for wdid in self.preset_fields.get('automobile_depicts')+ self.preset_fields.get('automobile_model'):
                    wdobj=self.get_wikidata_object(wdid)
                    category = self.get_category_for_object_in_location(wdobj,place_wdobj)
                    if category is None:
                        category = self.wdobj_category(wdobj)
                    if category is None or category == '' or category.strip()=='Category:':
                        self.log_signal.emit(f"Error: please set category for http://wikidata.org/wiki/{wdid}")
                    export_depicts.append(wdobj['id'])    
                    
                    self.log_signal.emit(category)
                    if category is not None:
                        if 'Category:' not in category:
                            category = 'Category:'+category
                        categories.append(category)
                        category_for_location_needed = False
                

                categories = [x for x in categories if x is not None]
                categories = [f"[[{item}]]\n" for item in categories]
                categories = list(set(categories))
                
                if len(categories)>0:
                    categories_text="\n".join(categories)  
                    
                cityname = city_wdobj['labels']['en']['value']
                placename = place_wdobj['labels']['en']['value']
                model = model_wdobj['labels']['en']['value']
                registration=self.preset_fields.get('automobile_registration','')
                if registration != '': registration+=' '
                commons_filename = f"{model} {cityname} {registration}{timestamp2}{ext}"
                short_description = f"{model} {registration}in {cityname}, {placename}"
                export_place_of_creation_wdid = place_wdobj['id']
            
            elif self.preset=='train':
                #categories
                categories=list()
                categories_text=''
             
                place_wdobj = self.get_wikidata_object(self.preset_fields.get('train_place','')[0])
                model_wdobj = self.get_wikidata_object(self.preset_fields.get('train_model','')[0])
                                
                if self.check_wdobj_have_adm_loc(place_wdobj) == False: description_failed = True
                if self.check_wdobj_have_labels(place_wdobj) == False: description_failed = True
                if self.check_wdobj_have_labels(model_wdobj) == False: description_failed = True                
                              
                categories.append(self.wdobj_category(place_wdobj) )
                categories.append('Category:Railway photographs taken on '+dateyyyymmdd)
                
                for wdid in self.preset_fields.get('train_depicts')+ self.preset_fields.get('train_model'):
                    wdobj=self.get_wikidata_object(wdid)
                    category = self.get_category_for_object_in_location(wdobj,place_wdobj)
                    if category is None:
                        category = self.wdobj_category(wdobj)
                    if category is None or category == '' or category.strip()=='Category:':
                        self.log_signal.emit(f"Error: please set category for http://wikidata.org/wiki/{wdid}")
                    export_depicts.append(wdobj['id'])    
                    
                    self.log_signal.emit(category)
                    if category is not None:
                        if 'Category:' not in category:
                            category = 'Category:'+category
                        categories.append(category)
                        category_for_location_needed = False
                

                categories = [x for x in categories if x is not None]
                categories = [f"[[{item}]]\n" for item in categories]
                categories = list(set(categories))
                
                if len(categories)>0:
                    categories_text="\n".join(categories)  
                    

                placename = place_wdobj['labels']['en']['value']
                model = model_wdobj['labels']['en']['value']
                registration=self.preset_fields.get('train_identification','')
                commons_filename = f"{registration} {placename} {timestamp2}{ext}"
                short_description = f"{registration}, {placename}"
                export_place_of_creation_wdid = place_wdobj['id']
            
            elif self.preset=='bus':
                #categories
                categories=list()
                categories_text=''
                
                place_wdobj = self.get_wikidata_object(self.preset_fields.get('bus_place','')[0])
                city_wdobj = self.get_wikidata_object(self.preset_fields.get('bus_city','')[0])
                model_wdobj = self.get_wikidata_object(self.preset_fields.get('bus_model','')[0])
                                
                if self.check_wdobj_have_adm_loc(place_wdobj) == False: description_failed = True
                if self.check_wdobj_have_labels(place_wdobj) == False: description_failed = True
                if self.check_wdobj_have_labels(city_wdobj) == False: description_failed = True
                if self.check_wdobj_have_labels(model_wdobj) == False: description_failed = True                
                                
                categories.append(self.wdobj_category(place_wdobj) )
                bus_number = self.preset_fields.get('bus_number','').strip() 
                if bus_number != '':
                    categories.append('Category:Number '+bus_number + ' on buses')
                    
                # route
                if self.preset_fields.get('bus_route','') != '':
                    route=self.preset_fields.get('bus_route','')                                                              
                    city_in_commons = self.wdobj_category(city_wdobj).replace('Category:','')
                    categories.append(f'Category:Buses on route {route} in {city_in_commons}')
                   
                for wdid in self.preset_fields.get('bus_depicts')+ self.preset_fields.get('bus_model') + ['Q5638'] + self.preset_fields.get('bus_place',''):
                    wdobj=self.get_wikidata_object(wdid)
                    category = self.get_category_for_object_in_location(wdobj,place_wdobj)
                    if category is None:
                        category = self.wdobj_category(wdobj)
                    if category is None or category == '' or category.strip()=='Category:':
                        self.log_signal.emit(f"Error: please set category for http://wikidata.org/wiki/{wdid}")
                    export_depicts.append(wdobj['id'])    
                    
                    self.log_signal.emit(category)
                    if category is not None:
                        if 'Category:' not in category:
                            category = 'Category:'+category
                        categories.append(category)
                        category_for_location_needed = False
                

                categories = [x for x in categories if x is not None]
                categories = [f"[[{item}]]\n" for item in categories]
                categories = list(set(categories))
                
                if len(categories)>0:
                    categories_text="\n".join(categories)  
                    

                placename = place_wdobj['labels']['en']['value']
                model = model_wdobj['labels']['en']['value']
                cityname = city_wdobj['labels']['en']['value']
                identification=self.preset_fields.get('bus_identification','').strip()
                if self.preset_fields.get('bus_route','') != '':
                    routetext='. Route '+self.preset_fields.get('bus_route','')
                else:
                    routetext=''
                commons_filename = self.normalize_spaces(f"{cityname} bus {identification} {model}  {timestamp2}{ext}")
                short_description = f"{cityname} bus {identification} {placename}{routetext}"
                export_place_of_creation_wdid = place_wdobj['id']
            
            elif self.preset=='trolleybus':
                #categories
                categories=list()
                categories_text=''
                
                places = self.preset_fields.get(self.preset+"_place", [])
                if not places:
                    raise ValueError("Missing required 'place' value.")
                
                citys = self.preset_fields.get(self.preset+"_city", [])
                if not citys:
                    raise ValueError("Missing required 'city' value.")
                
                models = self.preset_fields.get(self.preset+"_model", [])
                if not models:
                    raise ValueError("Missing required 'model' value.")
                                
                place_wdobj = self.get_wikidata_object(self.preset_fields.get(self.preset+'_place','')[0])
                city_wdobj = self.get_wikidata_object(self.preset_fields.get(self.preset+'_city','')[0])
                model_wdobj = self.get_wikidata_object(self.preset_fields.get(self.preset+'_model','')[0])
                                
                if self.check_wdobj_have_adm_loc(place_wdobj) == False: description_failed = True
                if self.check_wdobj_have_labels(place_wdobj) == False: description_failed = True
                if self.check_wdobj_have_labels(city_wdobj) == False: description_failed = True
                if self.check_wdobj_have_labels(model_wdobj) == False: description_failed = True                
                                
                categories.append(self.wdobj_category(place_wdobj) )
                trolleybus_number = self.preset_fields.get('trolleybus_number','').strip() 
                if trolleybus_number != '':
                    categories.append('Category:Number '+trolleybus_number + ' on trolleybuses')
                    
                # route
                if self.preset_fields.get('trolleybus_route','') != '':
                    route=self.preset_fields.get('trolleybus_route','')                                                              
                    city_in_commons = self.wdobj_category(city_wdobj).replace('Category:','')
                    categories.append(f'Category:Trolleybuses on route {route} in {city_in_commons}')
                   
                for wdid in self.preset_fields.get('trolleybus_depicts')+ self.preset_fields.get('trolleybus_model') + ['Q5639'] + self.preset_fields.get('trolleybus_place',''):
                    wdobj=self.get_wikidata_object(wdid)
                    category = self.get_category_for_object_in_location(wdobj,place_wdobj)
                    if category is None:
                        category = self.wdobj_category(wdobj)
                    if category is None or category == '' or category.strip()=='Category:':
                        self.log_signal.emit(f"Error: please set category for http://wikidata.org/wiki/{wdid}")
                    export_depicts.append(wdobj['id'])    
                    
                    self.log_signal.emit(category)
                    if category is not None:
                        if 'Category:' not in category:
                            category = 'Category:'+category
                        categories.append(category)
                        category_for_location_needed = False
                

                categories = [x for x in categories if x is not None]
                categories = [f"[[{item}]]\n" for item in categories]
                categories = list(set(categories))
                
                if len(categories)>0:
                    categories_text="".join(categories)  
                    

                placename = place_wdobj['labels']['en']['value']
                model = model_wdobj['labels']['en']['value']
                cityname = city_wdobj['labels']['en']['value']
                identification=self.preset_fields.get('trolleybus_identification','').strip()
                if self.preset_fields.get('trolleybus_route','') != '':
                    routetext='. Route '+self.preset_fields.get('trolleybus_route','')
                else:
                    routetext=''
                commons_filename = self.normalize_spaces(f"{cityname} trolleybus {identification} {model}  {timestamp2}{ext}")
                short_description = f"{cityname} trolleybus {identification} {placename}{routetext}"
                export_place_of_creation_wdid = place_wdobj['id']
                         
                        
            # Presets end
            if not self.camera_location_lat or not self.camera_location_lon:
                self.log_signal.emit(f"Error: please set camera location coordinates")
                description_failed = True
            
            if description_failed:
                return
            

                


            description = f"""=={{{{int:filedesc}}}}==
{{{{Information
|other_fields_1 =
{{{{Information field
 |name  = {{{{Label|P1071|link=-|capitalization=ucfirst}}}}
 |value = {{{{#invoke:Information|SDC_Location|icon=true}}}} {{{{#if:{{{{#property:P1071|from=M{{{{PAGEID}}}} }}}}}}|(<small>{{{{#invoke:PropertyChain|PropertyChain|qID={{{{#invoke:WikidataIB |followQid |props=P1071}}}}|pID=P131|endpID=P17}}}}</small>)}}}} }}}}
{{{{Information field
 |name  = {{{{Label|P180|link=-|capitalization=ucfirst}}}}
 |value = {{{{#property:P180|from=M{{{{PAGEID}}}} }}}} }}}}
|source={{{{Own work}}}}  
|date={{{{Taken on|{exifdata['dt_iso']}|source=EXIF}}}}
|author=[[User:{self.username}|{self.username}]]
}}}}
{{{{Location dec|{self.camera_location_lat}|{self.camera_location_lon}}}}}

=={{{{int:license-header}}}}==
{{{{self|cc-by-4.0}}}}

[[Category:Uploaded with Turbo Wiki Uploader]]
[[Category:Photographs by {self.username}]]
{categories_text}
"""


            
            description_dict={
            'commons_filename':commons_filename,
            'description':description,
            'short_description':short_description,
            'place_of_creation':export_place_of_creation_wdid,
            'depicts':export_depicts,
            }
            self.description_generated.emit(description_dict)

        except Exception as e:
            self.log_signal.emit(f"Error generating description: {str(e)}")
            



    def search_commonscat_by_2_wikidata(self,subject_id: str, country_id: str) -> dict:
        """Executes a SPARQL query on Wikidata using subject and country entity IDs.

        Args:
            subject_id: The Wikidata entity ID for the subject (e.g., 'Q146')
            country_id: The Wikidata entity ID for the country (e.g., 'Q30')

        Returns:
            A dictionary containing the JSON response bindings from Wikidata.
        """
        # 1. Define the SPARQL endpoint URL
        url = "https://query.wikidata.org/sparql"

        # 2. Set up the template query string
        query_template = Template(
            """SELECT ?item ?itemLabel ?commonsCategory ?sitelink WHERE {
  ?item wdt:P971 wd:$subject .
  ?item wdt:P971 wd:$country .
  
  # Selects P373 (Wikimedia Commons category text string)
  OPTIONAL { ?item wdt:P373 ?commonsCategory. }
  
  # Selects the formal Wikimedia Commons category sitelink URL
  OPTIONAL {
    ?sitelink schema:about ?item ;
              schema:isPartOf <https://commons.wikimedia.org/> .
  }
  
  SERVICE wikibase:label { bd:serviceParam wikibase:language "[AUTO_LANGUAGE],en". }
}"""

        )

        # 3. Substitute placeholders with the provided parameters
        # Note: "[auto_language]" changed to "[style_language],en" for API compatibility
        sparql_query = query_template.substitute(
            subject=subject_id, country=country_id
        )

        # 4. Configure headers (Wikidata requires a specific User-Agent)
        headers = {
            "User-Agent": self.USERAGENT,
            "Accept": "application/sparql-results+json",
        }
        


        # 5. Execute the HTTP GET request

        response = requests.get(
            url, params={"query": sparql_query, "format": "json"}, headers=headers
        )

        # 6. Raise an exception for HTTP error codes
        response.raise_for_status()

        # 7. Extract and return the inner data list
        data = response.json()
        if data['results']['bindings']==[]:
            return None
        sitelink_category=data.get("results", {}).get("bindings", [])[0].get("sitelink",{}).get("value",'').replace('https://commons.wikimedia.org/wiki/Category:','')
        P373_category=data.get("results", {}).get("bindings", [])[0].get("commonsCategory",{}).get("value",'')

        return sitelink_category if sitelink_category is not None else P373_category
    
    def get_upper_location_wdid(self,location_wdobj):
        has_claims = False
        try:
            v=location_wdobj['claims']['P131'][0]['mainsnak']['datavalue']['value']['id']
            has_claims=True
        except:
            return None
        #get prefered or not depracated or frist claim P131
        if has_claims == False:
            return None
        
        ranks = list()
        for claim in location_wdobj['claims']['P131']:
            rank = claim['rank']
            if rank=='preferred':
                return claim['mainsnak']['datavalue']['value']['id']
        
        for claim in location_wdobj['claims']['P131']:
            rank = claim['rank']        
            if rank=='normal':
                return claim['mainsnak']['datavalue']['value']['id']
            
           
            
    def is_category_exists(self,category_name) -> bool:  
        api_url = "https://commons.wikimedia.org/w/api.php"
        headers = {
            "User-Agent": self.USERAGENT
        }
        params = {
            "action": "query",
            "format": "json",
            "titles": f"Category:{category_name}"
        }

        try:
            response = requests.get(api_url, headers=headers, params=params)
            response.raise_for_status()
            data = response.json()
            
            # Extract pages from the response
            pages = data.get("query", {}).get("pages", {})
            
            # MediaWiki returns a page ID of "-1" if the page/category does not exist
            for page_id in pages.keys():
                if int(page_id) > 0:
                    return True
                    
            return False
            
        except requests.exceptions.RequestException as e:
            print(f"API Request failed: {e}")
            return False


        
    def get_category_for_object_in_location(self, object_wdobj, location_wdobj):
        stop_hieraechy_walk = False
        cnt = 0
        while not stop_hieraechy_walk:
            cnt = cnt + 1
            if cnt > 9:
                stop_hieraechy_walk = True
            object_name = self.wdobj_category(object_wdobj).replace('Category:','')
            lc=self.wdobj_category(location_wdobj)
            if lc is None: lc=''
            location_name = lc.replace('Category:','')
            msg = f"Search Wikidata for category combines topics 〚{object_wdobj.get('labels',{}).get('en',{}).get('value','')}〛〚{location_wdobj.get('labels',{}).get('en',{}).get('value','')}〛"
            self.log_signal.emit(msg)
            #print(msg)
            category = self.search_commonscat_by_2_wikidata(object_wdobj['id'],location_wdobj['id'])
            if category is not None: 
                return category
            suggested_category = f'{object_name} in {location_name}'
            msg=f'Check if exists [[Category:{suggested_category}]]'
            self.log_signal.emit(msg)
            #print(msg)
            if self.is_category_exists(suggested_category):
                return suggested_category
            
            upper_wdid=self.get_upper_location_wdid(location_wdobj)
            if upper_wdid is None:
                return None
            upper_wdobj = self.get_wikidata_object(upper_wdid)
            location_wdobj = upper_wdobj