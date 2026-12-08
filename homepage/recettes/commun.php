<?php
// -------------------------------------------------------------------------- //
// rayons (dans l'ordre d'affichage de la liste de courses)
// -------------------------------------------------------------------------- //
$gRayons =
    array('vin',
          'conserve',
          'épicerie',
          'condiment',
          'cuisine-du-monde',
          'féculent',
          'confiture',
          'gâteau',
          'pâtisserie',
          'charcuterie',
          'fromage',
          'oeuf',
          'lait',
          'fruit',
          'légume',
          'viande',
          'laitage',
          'boulangerie',
          'poisson',
          'surgelé');

// -------------------------------------------------------------------------- //
// types : nombre maximum par semaine
// -------------------------------------------------------------------------- //
$MAX = array('le' => 4,
             'fe' => 2,
             'pa' => 2,
             'ta' => 2,
             'oe' => 2,
             'pt' => 2,
             'po' => 1);

$gTypes = array('le' => 'légumes',
                'fe' => 'féculents',
                'pa' => 'pâtes',
                'ta' => 'tartes',
                'oe' => 'oeufs',
                'pt' => 'pommes de terre',
                'po' => 'poissons');

$gSaisons = array(' ' => 'toutes',
                  '1' => 'hiver',
                  '2' => 'printemps',
                  '3' => 'été',
                  '4' => 'automne');

// -------------------------------------------------------------------------- //
// accesLocal : vrai si la requete vient de la machine elle-meme
// -------------------------------------------------------------------------- //
function accesLocal()
{
    return in_array($_SERVER['REMOTE_ADDR'] ?? '', array('127.0.0.1', '::1'));
}

// -------------------------------------------------------------------------- //
// genererTermes : contenu de termes.php a partir des noms de recettes
// (un nom par ligne de recettes.txt, dans le meme ordre)
// -------------------------------------------------------------------------- //
function genererTermes($noms)
{
    $s = array();
    foreach ($noms as $i => $v) {
        $t = explode(' ', trim(str_replace('\'', ' ', $v)));
        foreach ($t as $v) {
            if (strlen($v) < 3 || $v == 'aux') {
                continue;
            }
            $ligne = strtolower($v).sprintf('%03d', $i);
            $s[]   = strtr(iconv('UTF-8', 'ISO-8859-1//TRANSLIT', $ligne),
                           iconv('UTF-8', 'ISO-8859-1', 'àâéèÉô'),
                           'aaeeeo');
        }
    }
    sort($s);
    $r = '<?php $termes = array('."\n";
    foreach ($s as $v) {
        $r .= "'".$v."',\n";
    }
    return $r.'); ?>'."\n";
}
?>
