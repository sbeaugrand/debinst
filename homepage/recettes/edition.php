<?php
// -------------------------------------------------------------------------- //
// Edition de recettes.txt et ingredients.txt (usage local uniquement)
// -------------------------------------------------------------------------- //
require_once('commun.php');
if (! accesLocal()) {
    http_response_code(403);
    exit('accès refusé');
}

define('F_RECETTES',    'recettes.txt');
define('F_INGREDIENTS', 'ingredients.txt');
define('F_TERMES',      'termes.php');

function h($s)
{
    return htmlspecialchars($s, ENT_QUOTES, 'UTF-8');
}

// -------------------------------------------------------------------------- //
// lecture
// -------------------------------------------------------------------------- //
function lireRecettes()
{
    $r = array();
    foreach (file(F_RECETTES, FILE_IGNORE_NEW_LINES) as $l) {
        if (trim($l) == '') {
            continue;
        }
        $l = str_pad($l, 9);
        $r[] = array('poids'  => $l[0],
                     'saison' => $l[2],
                     'type'   => substr($l, 4, 2),
                     'nombre' => $l[7],
                     'nom'    => substr($l, 9));
    }
    return $r;
}

// nom => liste de lignes "rayon valeur", dans l'ordre du fichier
function lireIngredients()
{
    $r = array();
    $nom = null;
    foreach (file(F_INGREDIENTS, FILE_IGNORE_NEW_LINES) as $l) {
        if (trim($l) == '') {
            $nom = null;
        } else if ($nom === null) {
            $nom = $l;
            $r[$nom] = array();
        } else {
            $r[$nom][] = $l;
        }
    }
    return $r;
}

// -------------------------------------------------------------------------- //
// ecriture
// -------------------------------------------------------------------------- //
function ecrire($fichier, $contenu)
{
    $tmp = $fichier.'.tmp';
    if (file_put_contents($tmp, $contenu) === false || ! rename($tmp, $fichier)) {
        throw new Exception("écriture de $fichier impossible");
    }
}

function ecrireTout($recettes, $ingredients)
{
    $txt = '';
    $noms = array();
    foreach ($recettes as $r) {
        $txt .= $r['poids'].' '.$r['saison'].' '.$r['type'].' '.
            $r['nombre'].' '.$r['nom']."\n";
        $noms[] = $r['nom'];
    }
    $ing = '';
    foreach ($ingredients as $nom => $lignes) {
        $ing .= $nom."\n".implode('', array_map(function ($l) {
            return $l."\n";
        }, $lignes))."\n";
    }
    ecrire(F_RECETTES, $txt);
    ecrire(F_INGREDIENTS, $ing);
    ecrire(F_TERMES, genererTermes($noms));
}

function nomUtilise($recettes, $nom, $sauf)
{
    foreach ($recettes as $i => $r) {
        if ($i !== $sauf && $r['nom'] === $nom) {
            return true;
        }
    }
    return false;
}

// -------------------------------------------------------------------------- //
// traitement du formulaire
// -------------------------------------------------------------------------- //
$message = '';
$erreur  = '';
$n = $_GET['n'] ?? '';

if ($_SERVER['REQUEST_METHOD'] == 'POST') {
    $verrou = fopen(__FILE__, 'r');  // recettes.txt est remplacé par rename
    flock($verrou, LOCK_EX);
    try {
        $recettes    = lireRecettes();
        $ingredients = lireIngredients();
        $n = $_POST['n'] ?? 'nouvelle';
        $i = ($n === 'nouvelle') ? null : intval($n);
        if ($i !== null && ! isset($recettes[$i])) {
            throw new Exception('recette introuvable (le fichier a changé ?)');
        }
        if ($i !== null && $recettes[$i]['nom'] !== ($_POST['ancien'] ?? '')) {
            throw new Exception('le fichier a changé entre temps, rechargez');
        }

        if (isset($_POST['supprimer'])) {
            $nom = $recettes[$i]['nom'];
            array_splice($recettes, $i, 1);
            if (! nomUtilise($recettes, $nom, null)) {
                unset($ingredients[$nom]);
            }
            ecrireTout($recettes, $ingredients);
            $message = "« $nom » supprimée";
            $n = '';
        } else {
            $nom = preg_replace('/\s+/u', ' ', trim($_POST['nom'] ?? ''));
            $r = array('poids'  => $_POST['poids']  ?? '',
                       'saison' => $_POST['saison'] ?? ' ',
                       'type'   => $_POST['type']   ?? '',
                       'nombre' => $_POST['nombre'] ?? ' ',
                       'nom'    => $nom);
            if ($nom == '') {
                throw new Exception('nom vide');
            }
            if (! preg_match('/^[1-9]$/', $r['poids'])) {
                throw new Exception('poids invalide');
            }
            if (! isset($gSaisons[$r['saison']])) {
                throw new Exception('saison invalide');
            }
            if (! isset($gTypes[$r['type']])) {
                throw new Exception('type invalide');
            }
            if (! in_array($r['nombre'], array(' ', '1', '2'), true)) {
                throw new Exception('nombre invalide');
            }
            $lignes = array();
            $rayons = $_POST['rayon']  ?? array();
            $vals   = $_POST['valeur'] ?? array();
            foreach ($rayons as $k => $rayon) {
                $v = preg_replace('/\s+/u', ' ', trim($vals[$k] ?? ''));
                if ($v == '') {
                    continue;
                }
                if (! in_array($rayon, $gRayons, true)) {
                    throw new Exception("rayon invalide ($rayon)");
                }
                $lignes[] = $rayon.' '.$v;
            }

            if ($i === null) {
                $recettes[] = $r;
                $i = count($recettes) - 1;
            } else {
                $ancien = $recettes[$i]['nom'];
                $recettes[$i] = $r;
                // renommage : l'ancien bloc n'est gardé que s'il sert encore
                if ($ancien !== $nom && isset($ingredients[$ancien]) &&
                    ! nomUtilise($recettes, $ancien, null)) {
                    $pos = array_search($ancien, array_keys($ingredients), true);
                    $ingredients =
                        array_slice($ingredients, 0, $pos, true) +
                        array($nom => array()) +
                        array_slice($ingredients, $pos + 1, null, true);
                }
            }
            $ingredients[$nom] = $lignes;
            ecrireTout($recettes, $ingredients);
            $message = "« $nom » enregistrée";
            if (count($lignes) == 0) {
                $message .= ' (attention : aucun ingrédient)';
            }
            $n = (string) $i;
        }
    } catch (Exception $e) {
        $erreur = $e->getMessage();
    }
    flock($verrou, LOCK_UN);
    fclose($verrou);
}

$recettes    = lireRecettes();
$ingredients = lireIngredients();

if ($n === 'nouvelle') {
    $cour = array('poids' => '5', 'saison' => ' ', 'type' => 'le',
                  'nombre' => '1', 'nom' => '');
} else if ($n !== '' && isset($recettes[intval($n)])) {
    $cour = $recettes[intval($n)];
} else {
    $cour = null;
}
// en cas d'erreur, on réaffiche la saisie
if ($erreur != '' && ! isset($_POST['supprimer'])) {
    foreach (array('poids', 'saison', 'type', 'nombre', 'nom') as $k) {
        if (isset($_POST[$k])) {
            $cour[$k] = $_POST[$k];
        }
    }
    $lignesCour = array();
    foreach ($_POST['rayon'] ?? array() as $k => $rayon) {
        $lignesCour[] = $rayon.' '.($_POST['valeur'][$k] ?? '');
    }
} else if ($cour !== null) {
    $lignesCour = $ingredients[$cour['nom']] ?? array();
}

function options($tab, $sel)
{
    $r = '';
    foreach ($tab as $v => $label) {
        $r .= '<option value="'.h($v).'"'.((string) $v === (string) $sel ?
            ' selected' : '').'>'.h($label).'</option>';
    }
    return $r;
}
$optRayons = array_combine($gRayons, $gRayons);
?>
<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<title>Édition des recettes</title>
<style>
body { font-family: sans-serif; margin: 0; display: flex; height: 100vh; }
#liste { width: max-content; max-width: 50vw; border-right: 1px solid #ccc; overflow-y: auto;
         padding: .5em; box-sizing: border-box; flex-shrink: 0; }
#liste input { width: 100%; box-sizing: border-box; margin-bottom: .5em; }
#liste a { display: block; white-space: nowrap; overflow: hidden;
           text-overflow: ellipsis; padding: 2px 4px; text-decoration: none;
           color: #222; border-radius: 3px; }
#liste a:hover { background: #eee; }
#liste a.sel { background: #cde; }
#liste a .info { color: #888; font-size: 80%; margin-left: .5em; }
#liste a.sans { color: #b00; }
#edition { padding: 1em; overflow-y: auto; flex: 1; }
.ok { color: #070; } .err { color: #b00; }
td { padding: 2px 4px; }
#ing input[type=text] { width: 30em; }
</style>
</head>
<body>
<div id="liste">
<a href="recettes.php">← retour au menu</a>
<a href="?n=nouvelle"<?= $n === 'nouvelle' ? ' class="sel"' : '' ?>>+ nouvelle recette</a>
<hr>
<input type="search" id="filtre" placeholder="filtrer…" autofocus>
<?php foreach ($recettes as $i => $r): ?>
<a href="?n=<?= $i ?>" class="<?= (string) $i === $n ? 'sel' : '' ?><?=
    isset($ingredients[$r['nom']]) && count($ingredients[$r['nom']]) ?
    '' : ' sans' ?>"><?= h($r['nom']) ?>
<span class="info"><?= h($gTypes[$r['type']] ?? $r['type']) ?><?=
    $r['saison'] != ' ' ? ' · '.h($gSaisons[$r['saison']] ?? $r['saison']) : ''
?></span></a>
<?php endforeach; ?>
</div>

<div id="edition">
<?php if ($message != ''): ?><p class="ok"><?= h($message) ?></p><?php endif; ?>
<?php if ($erreur != ''): ?><p class="err">erreur : <?= h($erreur) ?></p><?php endif; ?>

<?php if ($cour === null): ?>
<p>Choisissez une recette dans la liste, ou créez-en une nouvelle.</p>
<p><?= count($recettes) ?> recettes. En rouge : recettes sans ingrédient.</p>
<?php else: ?>
<h2><?= $n === 'nouvelle' ? 'Nouvelle recette' : h($recettes[intval($n)]['nom']) ?></h2>
<form method="post" action="?n=<?= h($n) ?>">
<input type="hidden" name="n" value="<?= h($n) ?>">
<input type="hidden" name="ancien"
       value="<?= $n === 'nouvelle' ? '' : h($recettes[intval($n)]['nom']) ?>">
<table>
<tr><td>Nom</td><td><input type="text" name="nom" size="50" required
    value="<?= h($cour['nom']) ?>"></td></tr>
<tr><td>Poids</td><td><select name="poids"><?=
    options(array_combine(range(1, 9), range(1, 9)), $cour['poids'])
?></select> (probabilité relative de tirage)</td></tr>
<tr><td>Saison</td><td><select name="saison"><?=
    options($gSaisons, $cour['saison']) ?></select></td></tr>
<tr><td>Type</td><td><select name="type"><?=
    options($gTypes, $cour['type']) ?></select></td></tr>
<tr><td>Repas</td><td><select name="nombre"><?=
    options(array(' ' => '-', '1' => '1', '2' => '2 (restes)'), $cour['nombre'])
?></select></td></tr>
</table>

<h3>Ingrédients</h3>
<table id="ing">
<?php foreach (array_merge($lignesCour, array(' ')) as $l):
    list($rayon, $valeur) = array_pad(explode(' ', $l, 2), 2, ''); ?>
<tr><td><select name="rayon[]"><?= options($optRayons, $rayon) ?></select></td>
<td><input type="text" name="valeur[]" value="<?= h($valeur) ?>"></td>
<td><button type="button" onclick="this.closest('tr').remove()">✕</button></td></tr>
<?php endforeach; ?>
</table>
<template id="modele"><tr><td><select name="rayon[]"><?=
    options($optRayons, '') ?></select></td>
<td><input type="text" name="valeur[]"></td>
<td><button type="button" onclick="this.closest('tr').remove()">✕</button></td></tr></template>
<p><button type="button" id="ajout">+ ingrédient</button>
<small>(les lignes vides sont ignorées)</small></p>

<p><input type="submit" value="Enregistrer">
<?php if ($n !== 'nouvelle'): ?>
<input type="submit" name="supprimer" value="Supprimer" formnovalidate
       onclick="return confirm('Supprimer cette recette ?')">
<?php endif; ?>
</p>
</form>
<?php endif; ?>
</div>

<script>
document.getElementById('filtre').addEventListener('input', function () {
    var f = this.value.toLowerCase();
    document.querySelectorAll('#liste a[href^="?n="]').forEach(function (a) {
        if (a.getAttribute('href') == '?n=nouvelle') return;
        a.style.display =
            a.textContent.toLowerCase().indexOf(f) >= 0 ? '' : 'none';
    });
});
var ajout = document.getElementById('ajout');
if (ajout) {
    ajout.addEventListener('click', function () {
        var tr = document.getElementById('modele').content
            .firstElementChild.cloneNode(true);
        document.getElementById('ing').tBodies[0].appendChild(tr);
        tr.querySelector('input').focus();
    });
}
</script>
</body>
</html>
