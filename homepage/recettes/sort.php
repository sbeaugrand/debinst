<?php
require_once('commun.php');
print genererTermes(file('recettes.tmp', FILE_IGNORE_NEW_LINES));
?>
