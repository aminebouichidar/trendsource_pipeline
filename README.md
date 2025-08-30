# trendsource_ai

Product data :
Title : String
description : String
price : Float
Discount : Float
Currency : enum['GBP', 'USD']
first level category : List<String>
Brand : String
rating - only if the website uses Trustpilot etc : Float
comments - only if the website uses Trustpilot etc : String
images Urls : string
videos urls : String
Product url : String

News :
Title : String
Content : String
Comments : String
Views : Integer
Images : List<String>
Videos Urls : List<String>

Social media metrics :
CPA etc : Float

Social media content :
Post text : String
Comments : String
engagement : Integer


Output : 
Categories : ['kids', 'Womens cosmetics',  'Electronic accessories']

Next step: 
Finaliser le script d'orchestration, afin de lancer tout les scripts au même temps, avec des checkpoints pour relancer le script du point où il s'est arrêtté.

Vérifier les produits sur la page trending de chaque site
