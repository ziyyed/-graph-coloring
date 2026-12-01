#define _CRT_SECURE_NO_WARNINGS
#include <ctype.h>
#include <errno.h>
#include <inttypes.h>
#include <limits.h>
#include <omp.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MAX_SOMMETS_GRAPHE 20000U
#define MAX_TACHES_OPENMP 8192
#define PROFONDEUR_TACHES_DEFAUT 4

typedef struct {
    size_t nb_sommets;
    size_t nb_aretes;
    uint8_t *matrice_adjacence;
} Graphe;

typedef struct {
    int id_tache;
    int profondeur;
    int id_fil;
    double debut_s;
    double fin_s;
} EvenementTrace;

typedef struct {
    const Graphe *graphe;
    int limite_couleurs;
    int solution_trouvee;
    int *couleurs_solution;
    int profondeur_taches;
    int nombre_taches_creees;
    EvenementTrace *evenements;
    bool trace_active;
    double debut_trace_s;
    char *erreur;
    size_t capacite_erreur;
} RechercheParallele;

typedef struct {
    int nb_chromatique;
    bool coloriable;
    bool mode_decision;
    int *couleurs;
} ResultatResolution;

/*
 * REPÈRES POUR LA PRÉSENTATION — faites Ctrl+F pour trouver une section :
 * ALGORITHME 1/4 — GLOUTON SÉQUENTIEL : glouton_sequentiel
 * ALGORITHME 2/4 — GLOUTON OPENMP : glouton_openmp
 * ALGORITHME 3/4 — RETOUR ARRIÈRE SÉQUENTIEL : recherche_retour_arriere_sequentielle
 * ALGORITHME 4/4 — RETOUR ARRIÈRE OPENMP : recherche_retour_arriere_openmp
 * NOMBRE MINIMAL DE COULEURS : calculer_nombre_chromatique
 * VÉRIFICATION DE LA COLORATION : coloration_valide
 * SÉLECTION DU MODE : resoudre_une_fois
 */

static void definir_erreur(char *tampon, size_t capacite, const char *message) {
    if (tampon != NULL && capacite > 0) {
        snprintf(tampon, capacite, "%s", message);
    }
}

static bool charger_graphe(const char *chemin, Graphe *graphe, char *erreur, size_t capacite_erreur) {
    FILE *fichier = fopen(chemin, "rb");
    if (fichier == NULL) {
        snprintf(erreur, capacite_erreur, "Impossible d'ouvrir '%s': %s", chemin, strerror(errno));
        return false;
    }

    long long nb_sommets_lu = -1;
    if (fscanf(fichier, "%lld", &nb_sommets_lu) != 1 || nb_sommets_lu < 0 ||
        (unsigned long long)nb_sommets_lu > MAX_SOMMETS_GRAPHE) {
        definir_erreur(erreur, capacite_erreur, "La première valeur doit être un nombre de sommets entre 0 et 20000.");
        fclose(fichier);
        return false;
    }

    const size_t nb_sommets = (size_t)nb_sommets_lu;
    if (nb_sommets != 0 && nb_sommets > SIZE_MAX / nb_sommets) {
        definir_erreur(erreur, capacite_erreur, "La taille de la matrice dépasse les limites de la plateforme.");
        fclose(fichier);
        return false;
    }

    uint8_t *matrice_adjacence = NULL;
    if (nb_sommets != 0) {
        matrice_adjacence = (uint8_t *)malloc(nb_sommets * nb_sommets * sizeof(*matrice_adjacence));
        if (matrice_adjacence == NULL) {
            definir_erreur(erreur, capacite_erreur, "Mémoire insuffisante pour la matrice d'adjacence.");
            fclose(fichier);
            return false;
        }
    }

    for (size_t indice = 0; indice < nb_sommets * nb_sommets; ++indice) {
        int caractere;
        do {
            caractere = fgetc(fichier);
        } while (caractere != EOF && isspace((unsigned char)caractere));
        if (caractere != '0' && caractere != '1') {
            definir_erreur(erreur, capacite_erreur, "La matrice doit contenir exactement n² valeurs 0 ou 1.");
            free(matrice_adjacence);
            fclose(fichier);
            return false;
        }
        matrice_adjacence[indice] = (uint8_t)(caractere - '0');
    }

    int caractere;
    while ((caractere = fgetc(fichier)) != EOF) {
        if (!isspace((unsigned char)caractere)) {
            definir_erreur(erreur, capacite_erreur, "Le fichier contient des données après la matrice.");
            free(matrice_adjacence);
            fclose(fichier);
            return false;
        }
    }
    fclose(fichier);

    size_t nb_aretes = 0;
    for (size_t indice = 0; indice < nb_sommets; ++indice) {
        if (matrice_adjacence[indice * nb_sommets + indice] != 0) {
            definir_erreur(erreur, capacite_erreur, "La diagonale doit être nulle (aucune boucle)." );
            free(matrice_adjacence);
            return false;
        }
        for (size_t indice_voisin = indice + 1; indice_voisin < nb_sommets; ++indice_voisin) {
            if (matrice_adjacence[indice * nb_sommets + indice_voisin] != matrice_adjacence[indice_voisin * nb_sommets + indice]) {
                definir_erreur(erreur, capacite_erreur, "La matrice doit être symétrique pour un graphe non orienté.");
                free(matrice_adjacence);
                return false;
            }
            if (matrice_adjacence[indice * nb_sommets + indice_voisin]) {
                ++nb_aretes;
            }
        }
    }

    graphe->nb_sommets = nb_sommets;
    graphe->nb_aretes = nb_aretes;
    graphe->matrice_adjacence = matrice_adjacence;
    return true;
}

static void liberer_graphe(Graphe *graphe) {
    free(graphe->matrice_adjacence);
    graphe->matrice_adjacence = NULL;
    graphe->nb_sommets = 0;
    graphe->nb_aretes = 0;
}

/* VÉRIFICATION — rejette une couleur hors limite ou deux voisins de même couleur. */
static bool coloration_valide(const Graphe *graphe, const int *couleurs, int nb_couleurs) {
    if (graphe->nb_sommets == 0) {
        return nb_couleurs == 0;
    }
    for (size_t sommet = 0; sommet < graphe->nb_sommets; ++sommet) {
        if (couleurs[sommet] < 1 || couleurs[sommet] > nb_couleurs) {
            return false;
        }
        for (size_t voisin = sommet + 1; voisin < graphe->nb_sommets; ++voisin) {
            if (graphe->matrice_adjacence[sommet * graphe->nb_sommets + voisin] && couleurs[sommet] == couleurs[voisin]) {
                return false;
            }
        }
    }
    return true;
}

/* ALGORITHME 1/4 — GLOUTON SÉQUENTIEL
 * Parcourt les sommets dans l'ordre et choisit la première couleur disponible.
 */
static int glouton_sequentiel(const Graphe *graphe, int **sortie_couleurs) {
    const size_t nb_sommets = graphe->nb_sommets;
    int *couleurs = (int *)calloc(nb_sommets == 0 ? 1 : nb_sommets, sizeof(*couleurs));
    size_t *couleurs_voisines = (size_t *)calloc(nb_sommets + 1, sizeof(*couleurs_voisines));
    if (couleurs == NULL || couleurs_voisines == NULL) {
        free(couleurs);
        free(couleurs_voisines);
        return -1;
    }

    int nb_couleurs_utilisees = 0;
    for (size_t sommet = 0; sommet < nb_sommets; ++sommet) {
        for (size_t voisin = 0; voisin < nb_sommets; ++voisin) {
            if (graphe->matrice_adjacence[sommet * nb_sommets + voisin] && couleurs[voisin] > 0) {
                couleurs_voisines[couleurs[voisin]] = sommet + 1;
            }
        }
        int couleur = 1;
        while ((size_t)couleur <= nb_sommets && couleurs_voisines[couleur] == sommet + 1) {
            ++couleur;
        }
        couleurs[sommet] = couleur;
        if (couleur > nb_couleurs_utilisees) {
            nb_couleurs_utilisees = couleur;
        }
    }
    free(couleurs_voisines);
    *sortie_couleurs = couleurs;
    return nb_couleurs_utilisees;
}

/* ALGORITHME 2/4 — GLOUTON OPENMP
 * Garde le même ordre des sommets, mais examine leurs voisins en parallèle.
 */
static int glouton_openmp(const Graphe *graphe, int nombre_fils, int **sortie_couleurs) {
    const size_t nb_sommets = graphe->nb_sommets;
    int *couleurs = (int *)calloc(nb_sommets == 0 ? 1 : nb_sommets, sizeof(*couleurs));
    int *couleurs_interdites = (int *)calloc(nb_sommets + 1, sizeof(*couleurs_interdites));
    if (couleurs == NULL || couleurs_interdites == NULL) {
        free(couleurs);
        free(couleurs_interdites);
        return -1;
    }

    int nb_couleurs_utilisees = 0;
    /* L'équipe partage le graphe en lecture et les tableaux utilisés sommet par sommet. */
#pragma omp parallel num_threads(nombre_fils) shared(couleurs, couleurs_interdites, nb_couleurs_utilisees, graphe, nb_sommets)
    {
        for (size_t sommet = 0; sommet < nb_sommets; ++sommet) {
            /* Un seul thread remet à zéro le tableau partagé avant chaque examen. */
#pragma omp single
            {
                memset(couleurs_interdites, 0, (nb_sommets + 1) * sizeof(*couleurs_interdites));
            }

            /* L'ordre des sommets reste séquentiel; les colonnes de la ligne sont indépendantes. */
#pragma omp for schedule(static)
            for (long long voisin = 0; voisin < (long long)nb_sommets; ++voisin) {
                if (graphe->matrice_adjacence[sommet * nb_sommets + (size_t)voisin] && couleurs[voisin] > 0) {
                    const int couleur_voisine = couleurs[voisin];
                    /* Plusieurs voisins peuvent interdire la même couleur; atomic protège l'écriture. */
#pragma omp atomic write
                    couleurs_interdites[couleur_voisine] = 1;
                }
            }

            /* Un thread choisit la couleur après la fin du balayage des voisins. */
#pragma omp single
            {
                int couleur = 1;
                while ((size_t)couleur <= nb_sommets && couleurs_interdites[couleur]) {
                    ++couleur;
                }
                couleurs[sommet] = couleur;
                if (couleur > nb_couleurs_utilisees) {
                    nb_couleurs_utilisees = couleur;
                }
            }
        }
    }

    free(couleurs_interdites);
    *sortie_couleurs = couleurs;
    return nb_couleurs_utilisees;
}

/* AIDE PARTAGÉE — cette couleur est-elle libre chez les voisins du sommet ? */
static bool couleur_autorisee(const Graphe *graphe, const int *couleurs, size_t sommet, int couleur) {
    for (size_t voisin = 0; voisin < graphe->nb_sommets; ++voisin) {
        if (graphe->matrice_adjacence[sommet * graphe->nb_sommets + voisin] && couleurs[voisin] == couleur) {
            return false;
        }
    }
    return true;
}

/* ALGORITHME 3/4 — COLORATION EXACTE SÉQUENTIELLE PAR RETOUR ARRIÈRE
 * Essaie chaque couleur et revient en arrière si la suite devient impossible.
 */
static bool recherche_retour_arriere_sequentielle(const Graphe *graphe, int limite_couleurs, size_t sommet, int *couleurs) {
    /* Réussite : chaque sommet a reçu une couleur. */
    if (sommet == graphe->nb_sommets) {
        return true;
    }
    for (int couleur = 1; couleur <= limite_couleurs; ++couleur) {
        /* Essaie une couleur valide, puis passe au sommet suivant. */
        if (couleur_autorisee(graphe, couleurs, sommet, couleur)) {
            couleurs[sommet] = couleur;
            if (recherche_retour_arriere_sequentielle(graphe, limite_couleurs, sommet + 1, couleurs)) {
                return true;
            }
            /* Cette couleur mène à une impasse : l'annule et en essaie une autre. */
            couleurs[sommet] = 0;
        }
    }
    return false;
}

/* Lance la recherche exacte séquentielle avec une limite K fixée. */
static bool decider_retour_arriere_sequentiel(const Graphe *graphe, int limite_couleurs, int **sortie_couleurs) {
    if (limite_couleurs < 1 && graphe->nb_sommets != 0) {
        return false;
    }
    int *couleurs = (int *)calloc(graphe->nb_sommets == 0 ? 1 : graphe->nb_sommets, sizeof(*couleurs));
    if (couleurs == NULL) {
        return false;
    }
    if (graphe->nb_sommets == 0 || recherche_retour_arriere_sequentielle(graphe, limite_couleurs, 0, couleurs)) {
        *sortie_couleurs = couleurs;
        return true;
    }
    free(couleurs);
    return false;
}

/* ALGORITHME 4/4 — COLORATION EXACTE OPENMP PAR RETOUR ARRIÈRE
 * Ces fonctions partagent la première solution trouvée et gèrent les tâches.
 */
static bool solution_trouvee_atomique(const RechercheParallele *recherche) {
    int solution_trouvee = 0;
    /* L'accès atomique évite les lectures concurrentes ordinaires du drapeau partagé. */
#pragma omp atomic read
    solution_trouvee = recherche->solution_trouvee;
    return solution_trouvee != 0;
}

static int reserver_id_tache(RechercheParallele *recherche) {
    int id_tache = -1;
    /* critical met à jour le compteur partagé et limite les tâches créées. */
#pragma omp critical(budget_taches)
    {
        if (recherche->nombre_taches_creees < MAX_TACHES_OPENMP) {
            id_tache = recherche->nombre_taches_creees++;
        }
    }
    return id_tache;
}

static void publier_solution(RechercheParallele *recherche, const int *couleurs) {
    /* critical réserve la copie unique de la coloration; atomic publie le drapeau d'arrêt. */
#pragma omp critical(copie_solution)
    {
        int solution_trouvee = 0;
        /* La lecture atomique évite une course avec les tâches qui publient la solution. */
#pragma omp atomic read
        solution_trouvee = recherche->solution_trouvee;
        if (!solution_trouvee) {
            memcpy(recherche->couleurs_solution, couleurs, recherche->graphe->nb_sommets * sizeof(*couleurs));
            /* Les lecteurs atomiques voient la solution après sa copie complète. */
#pragma omp atomic write
            recherche->solution_trouvee = 1;
        }
    }
}

static void recherche_retour_arriere_openmp(RechercheParallele *recherche, size_t sommet, int *couleurs, int profondeur);

static void executer_branche_tache(RechercheParallele *recherche, int *couleurs_branche, size_t sommet_suivant,
                            int profondeur_suivante, int id_tache) {
    EvenementTrace *evenement = NULL;
    if (recherche->trace_active && profondeur_suivante == 2 && id_tache >= 0) {
        evenement = &recherche->evenements[id_tache];
        evenement->id_tache = id_tache;
        evenement->profondeur = profondeur_suivante;
        evenement->id_fil = omp_get_thread_num();
        evenement->debut_s = omp_get_wtime() - recherche->debut_trace_s;
    }

    recherche_retour_arriere_openmp(recherche, sommet_suivant, couleurs_branche, profondeur_suivante);

    if (evenement != NULL) {
        evenement->fin_s = omp_get_wtime() - recherche->debut_trace_s;
    }
    free(couleurs_branche);
}

/* Copie chaque branche pour que les tâches OpenMP aient leurs propres couleurs. */
static void recherche_retour_arriere_openmp(RechercheParallele *recherche, size_t sommet, int *couleurs, int profondeur) {
    if (solution_trouvee_atomique(recherche)) {
        return;
    }
    if (sommet == recherche->graphe->nb_sommets) {
        publier_solution(recherche, couleurs);
        return;
    }

    bool taches_enfants_creees = false;
    for (int couleur = 1; couleur <= recherche->limite_couleurs; ++couleur) {
        if (solution_trouvee_atomique(recherche)) {
            break;
        }
        if (!couleur_autorisee(recherche->graphe, couleurs, sommet, couleur)) {
            continue;
        }

        int id_tache = -1;
        if (profondeur < recherche->profondeur_taches) {
            id_tache = reserver_id_tache(recherche);
        }
        if (id_tache >= 0) {
            const size_t nb_sommets = recherche->graphe->nb_sommets;
            int *couleurs_branche = (int *)malloc((nb_sommets == 0 ? 1 : nb_sommets) * sizeof(*couleurs_branche));
            if (couleurs_branche == NULL) {
                /* En cas de pression mémoire, cette branche est traitée sur le thread courant. */
                couleurs[sommet] = couleur;
                recherche_retour_arriere_openmp(recherche, sommet + 1, couleurs, profondeur + 1);
                couleurs[sommet] = 0;
                continue;
            }
            memcpy(couleurs_branche, couleurs, nb_sommets * sizeof(*couleurs_branche));
            couleurs_branche[sommet] = couleur;
            const size_t sommet_suivant = sommet + 1;
            const int profondeur_suivante = profondeur + 1;
            /* firstprivate transmet l'état propre à la branche; search reste partagé. */
#pragma omp task firstprivate(couleurs_branche, sommet_suivant, profondeur_suivante, id_tache) shared(recherche)
            {
                executer_branche_tache(recherche, couleurs_branche, sommet_suivant, profondeur_suivante, id_tache);
            }
            taches_enfants_creees = true;
        } else {
            couleurs[sommet] = couleur;
            recherche_retour_arriere_openmp(recherche, sommet + 1, couleurs, profondeur + 1);
            couleurs[sommet] = 0;
        }
    }

    if (taches_enfants_creees) {
        /* taskwait synchronise les tâches enfants ; les accès partagés restent protégés séparément. */
#pragma omp taskwait
    }
}

static bool ecrire_gantt_csv(const char *chemin, const RechercheParallele *recherche,
                            char *erreur, size_t capacite_erreur) {
    FILE *fichier = fopen(chemin, "w");
    if (fichier == NULL) {
        snprintf(erreur, capacite_erreur, "Impossible d'écrire '%s': %s", chemin, strerror(errno));
        return false;
    }
    fprintf(fichier, "task_id,depth,thread_id,start_s,end_s,duration_s\n");
    for (int indice = 0; indice < recherche->nombre_taches_creees; ++indice) {
        const EvenementTrace *evenement = &recherche->evenements[indice];
        if (evenement->fin_s >= evenement->debut_s && evenement->debut_s >= 0.0) {
            fprintf(fichier, "%d,%d,%d,%.9f,%.9f,%.9f\n", evenement->id_tache, evenement->profondeur,
                    evenement->id_fil, evenement->debut_s, evenement->fin_s,
                    evenement->fin_s - evenement->debut_s);
        }
    }
    if (fclose(fichier) != 0) {
        definir_erreur(erreur, capacite_erreur, "Erreur lors de la fermeture du fichier Gantt.");
        return false;
    }
    return true;
}

static bool decider_retour_arriere_openmp(const Graphe *graphe, int limite_couleurs, int nombre_fils, int profondeur_taches,
                            const char *chemin_gantt, int **sortie_couleurs,
                            char *erreur, size_t capacite_erreur) {
    if (limite_couleurs < 1 && graphe->nb_sommets != 0) {
        return false;
    }
    int *couleurs_racine = (int *)calloc(graphe->nb_sommets == 0 ? 1 : graphe->nb_sommets, sizeof(*couleurs_racine));
    int *couleurs_solution = (int *)calloc(graphe->nb_sommets == 0 ? 1 : graphe->nb_sommets, sizeof(*couleurs_solution));
    if (couleurs_racine == NULL || couleurs_solution == NULL) {
        free(couleurs_racine);
        free(couleurs_solution);
        definir_erreur(erreur, capacite_erreur, "Mémoire insuffisante pour la recherche par retour arrière OpenMP.");
        return false;
    }
    if (graphe->nb_sommets == 0) {
        free(couleurs_racine);
        *sortie_couleurs = couleurs_solution;
        return true;
    }

    RechercheParallele recherche;
    memset(&recherche, 0, sizeof(recherche));
    recherche.graphe = graphe;
    recherche.limite_couleurs = limite_couleurs;
    recherche.couleurs_solution = couleurs_solution;
    recherche.profondeur_taches = profondeur_taches;
    recherche.trace_active = chemin_gantt != NULL;
    recherche.erreur = erreur;
    recherche.capacite_erreur = capacite_erreur;
    if (recherche.trace_active) {
        recherche.evenements = (EvenementTrace *)calloc(MAX_TACHES_OPENMP, sizeof(*recherche.evenements));
        if (recherche.evenements == NULL) {
            free(couleurs_racine);
            free(couleurs_solution);
            definir_erreur(erreur, capacite_erreur, "Mémoire insuffisante pour les événements Gantt.");
            return false;
        }
        for (int indice = 0; indice < MAX_TACHES_OPENMP; ++indice) {
            recherche.evenements[indice].debut_s = -1.0;
            recherche.evenements[indice].fin_s = -1.0;
        }
    }

    omp_set_dynamic(0);
    recherche.debut_trace_s = omp_get_wtime();
    /* Les tâches partagent le graphe et le résultat; couleurs_racine sert à lancer la racine. */
#pragma omp parallel num_threads(nombre_fils) shared(recherche, couleurs_racine)
    {
        /* Un seul thread crée la recherche initiale. */
#pragma omp single
        {
            recherche_retour_arriere_openmp(&recherche, 0, couleurs_racine, 0);
            /* Attend les branches créées avant de quitter la région single. */
#pragma omp taskwait
        }
    }

    const bool solution_trouvee = recherche.solution_trouvee != 0;
    if (recherche.trace_active && !ecrire_gantt_csv(chemin_gantt, &recherche, erreur, capacite_erreur)) {
        free(recherche.evenements);
        free(couleurs_racine);
        free(couleurs_solution);
        return false;
    }
    free(recherche.evenements);
    free(couleurs_racine);
    if (!solution_trouvee) {
        free(couleurs_solution);
        return false;
    }
    *sortie_couleurs = couleurs_solution;
    return true;
}

/* NOMBRE MINIMAL DE COULEURS
 * Le glouton donne une borne haute ; teste K=1,2,... jusqu'à trouver une solution.
 */
static bool calculer_nombre_chromatique(const Graphe *graphe, bool parallele, int nombre_fils, int profondeur_taches,
                            int **sortie_couleurs, int *sortie_nb_chromatique,
                            char *erreur, size_t capacite_erreur) {
    if (graphe->nb_sommets == 0) {
        *sortie_couleurs = (int *)calloc(1, sizeof(**sortie_couleurs));
        *sortie_nb_chromatique = 0;
        return *sortie_couleurs != NULL;
    }

    int *couleurs_borne_superieure = NULL;
    const int borne_superieure = glouton_sequentiel(graphe, &couleurs_borne_superieure);
    if (borne_superieure < 0) {
        definir_erreur(erreur, capacite_erreur, "Mémoire insuffisante pour la borne gloutonne.");
        return false;
    }

    for (int limite_couleurs = 1; limite_couleurs <= borne_superieure; ++limite_couleurs) {
        int *couleurs_candidates = NULL;
        const bool solution_trouvee = parallele
            ? decider_retour_arriere_openmp(graphe, limite_couleurs, nombre_fils, profondeur_taches, NULL, &couleurs_candidates, erreur, capacite_erreur)
            : decider_retour_arriere_sequentiel(graphe, limite_couleurs, &couleurs_candidates);
        if (solution_trouvee) {
            free(couleurs_borne_superieure);
            *sortie_couleurs = couleurs_candidates;
            *sortie_nb_chromatique = limite_couleurs;
            return true;
        }
        if (erreur != NULL && capacite_erreur > 0 && erreur[0] != '\0') {
            free(couleurs_borne_superieure);
            return false;
        }
    }

    /* La coloration gloutonne valide garantit l'arrêt à la borne supérieure. */
    *sortie_couleurs = couleurs_borne_superieure;
    *sortie_nb_chromatique = borne_superieure;
    return true;
}

static void liberer_resultat(ResultatResolution *resultat) {
    free(resultat->couleurs);
    memset(resultat, 0, sizeof(*resultat));
}

static bool resoudre_une_fois(const Graphe *graphe, const char *mode, int nombre_fils, int profondeur_taches,
                       bool limite_k_presente, int limite_k_demandee, ResultatResolution *resultat,
                       char *erreur, size_t capacite_erreur) {
    memset(resultat, 0, sizeof(*resultat));
    /* SÉLECTION DU MODE : le nom choisi lance l'algorithme glouton ou exact. */
    const bool est_parallele = strcmp(mode, "greedy-omp") == 0 || strcmp(mode, "exact-omp") == 0;
    const bool est_exact = strcmp(mode, "exact-seq") == 0 || strcmp(mode, "exact-omp") == 0;
    if (limite_k_presente && !est_exact) {
        definir_erreur(erreur, capacite_erreur, "L'option --k est réservée aux modes exact-seq et exact-omp.");
        return false;
    }

    if (limite_k_presente) {
        resultat->mode_decision = true;
        resultat->coloriable = est_parallele
            ? decider_retour_arriere_openmp(graphe, limite_k_demandee, nombre_fils, profondeur_taches, NULL, &resultat->couleurs,
                              erreur, capacite_erreur)
            : decider_retour_arriere_sequentiel(graphe, limite_k_demandee, &resultat->couleurs);
        if (!resultat->coloriable && erreur != NULL && capacite_erreur > 0 && erreur[0] != '\0') {
            return false;
        }
        resultat->nb_chromatique = limite_k_demandee;
        return true;
    }

    resultat->mode_decision = false;
    if (strcmp(mode, "greedy-seq") == 0) {
        resultat->nb_chromatique = glouton_sequentiel(graphe, &resultat->couleurs);
    } else if (strcmp(mode, "greedy-omp") == 0) {
        resultat->nb_chromatique = glouton_openmp(graphe, nombre_fils, &resultat->couleurs);
    } else {
        resultat->coloriable = calculer_nombre_chromatique(graphe, est_parallele, nombre_fils, profondeur_taches,
                                            &resultat->couleurs, &resultat->nb_chromatique,
                                            erreur, capacite_erreur);
        return resultat->coloriable;
    }
    resultat->coloriable = resultat->nb_chromatique >= 0;
    if (!resultat->coloriable) {
        definir_erreur(erreur, capacite_erreur, "Mémoire insuffisante pendant le coloriage glouton.");
        return false;
    }
    return true;
}

static bool ecrire_trace_apres_resolution(const Graphe *graphe, int nb_chromatique,
                                    const char *chemin, int nombre_fils,
                                    char *erreur, size_t capacite_erreur) {
    int limite_k_trace = nb_chromatique > 1 ? nb_chromatique - 1 : 1;
    int *couleurs_temporaires = NULL;
    bool solution_trouvee = decider_retour_arriere_openmp(graphe, limite_k_trace, nombre_fils, 2, chemin, &couleurs_temporaires, erreur, capacite_erreur);
    free(couleurs_temporaires);
    if (erreur != NULL && capacite_erreur > 0 && erreur[0] != '\0') {
        return false;
    }
    (void)solution_trouvee;
    return true;
}

static bool lire_entier_positif(const char *texte, int minimum, int maximum, int *valeur) {
    char *fin_texte = NULL;
    errno = 0;
    long valeur_lue = strtol(texte, &fin_texte, 10);
    if (errno != 0 || fin_texte == texte || *fin_texte != '\0' || valeur_lue < minimum || valeur_lue > maximum) {
        return false;
    }
    *valeur = (int)valeur_lue;
    return true;
}

static void afficher_aide(const char *nom_programme) {
    fprintf(stderr,
        "Usage : %s GRAPHE MODE [--threads N] [--task-depth 1..4] [--repeat N] [--batch N] [--warmup N] [--k K] [--gantt CSV] [--json]\n"
        "Modes : greedy-seq, greedy-omp, exact-seq, exact-omp\n",
        nom_programme);
}

int main(int nombre_arguments, char **arguments) {
    if (nombre_arguments < 3) {
        afficher_aide(arguments[0]);
        return 2;
    }

    const char *chemin_graphe = arguments[1];
    const char *mode = arguments[2];
    if (strcmp(mode, "greedy-seq") != 0 && strcmp(mode, "greedy-omp") != 0 &&
        strcmp(mode, "exact-seq") != 0 && strcmp(mode, "exact-omp") != 0) {
        afficher_aide(arguments[0]);
        return 2;
    }

    int nombre_fils = 1;
    int profondeur_taches = PROFONDEUR_TACHES_DEFAUT;
    int repetitions = 1;
    int taille_lot = 1;
    int nombre_echauffements = 0;
    int limite_k_demandee = 0;
    bool limite_k_presente = false;
    bool sortie_json = false;
    const char *chemin_gantt = NULL;
    for (int indice = 3; indice < nombre_arguments; ++indice) {
        if (strcmp(arguments[indice], "--threads") == 0 && indice + 1 < nombre_arguments) {
            if (!lire_entier_positif(arguments[++indice], 1, 256, &nombre_fils)) {
                fprintf(stderr, "--threads doit être compris entre 1 et 256.\n");
                return 2;
            }
        } else if (strcmp(arguments[indice], "--task-depth") == 0 && indice + 1 < nombre_arguments) {
            if (!lire_entier_positif(arguments[++indice], 1, 4, &profondeur_taches)) {
                fprintf(stderr, "--task-depth doit être compris entre 1 et 4.\n");
                return 2;
            }
        } else if (strcmp(arguments[indice], "--repeat") == 0 && indice + 1 < nombre_arguments) {
            if (!lire_entier_positif(arguments[++indice], 1, 100, &repetitions)) {
                fprintf(stderr, "--repeat doit être compris entre 1 et 100.\n");
                return 2;
            }
        } else if (strcmp(arguments[indice], "--batch") == 0 && indice + 1 < nombre_arguments) {
            if (!lire_entier_positif(arguments[++indice], 1, 1000000, &taille_lot)) {
                fprintf(stderr, "--batch doit être compris entre 1 et 1000000.\n");
                return 2;
            }
        } else if (strcmp(arguments[indice], "--warmup") == 0 && indice + 1 < nombre_arguments) {
            if (!lire_entier_positif(arguments[++indice], 0, 20, &nombre_echauffements)) {
                fprintf(stderr, "--warmup doit être compris entre 0 et 20.\n");
                return 2;
            }
        } else if (strcmp(arguments[indice], "--k") == 0 && indice + 1 < nombre_arguments) {
            if (!lire_entier_positif(arguments[++indice], 1, INT_MAX, &limite_k_demandee)) {
                fprintf(stderr, "--k doit être un entier positif.\n");
                return 2;
            }
            limite_k_presente = true;
        } else if (strcmp(arguments[indice], "--gantt") == 0 && indice + 1 < nombre_arguments) {
            chemin_gantt = arguments[++indice];
        } else if (strcmp(arguments[indice], "--json") == 0) {
            sortie_json = true;
        } else {
            fprintf(stderr, "Option inconnue ou sans valeur: %s\n", arguments[indice]);
            afficher_aide(arguments[0]);
            return 2;
        }
    }
    if (chemin_gantt != NULL && (strcmp(mode, "exact-omp") != 0 || limite_k_presente)) {
        fprintf(stderr, "--gantt exige exact-omp sans option --k.\n");
        return 2;
    }

    Graphe graphe = {0, 0, NULL};
    char erreur[512] = {0};
    if (!charger_graphe(chemin_graphe, &graphe, erreur, sizeof(erreur))) {
        fprintf(stderr, "%s\n", erreur);
        return 1;
    }

    double *durees = (double *)calloc((size_t)repetitions, sizeof(*durees));
    if (durees == NULL) {
        fprintf(stderr, "Mémoire insuffisante pour les mesures.\n");
        liberer_graphe(&graphe);
        return 1;
    }

    omp_set_dynamic(0);
    ResultatResolution dernier_resultat = {0};
    for (int indice = 0; indice < nombre_echauffements; ++indice) {
        ResultatResolution resultat_echauffement_lot = {0};
        for (int indice_lot = 0; indice_lot < taille_lot; ++indice_lot) {
            ResultatResolution resultat_echauffement = {0};
            erreur[0] = '\0';
            if (!resoudre_une_fois(&graphe, mode, nombre_fils, profondeur_taches, limite_k_presente, limite_k_demandee,
                            &resultat_echauffement, erreur, sizeof(erreur))) {
                fprintf(stderr, "Échauffement: %s\n", erreur[0] ? erreur : "échec du solveur");
                liberer_resultat(&resultat_echauffement);
                liberer_resultat(&resultat_echauffement_lot);
                free(durees);
                liberer_graphe(&graphe);
                return 1;
            }
            liberer_resultat(&resultat_echauffement_lot);
            resultat_echauffement_lot = resultat_echauffement;
        }
        liberer_resultat(&resultat_echauffement_lot);
    }

    for (int indice = 0; indice < repetitions; ++indice) {
        ResultatResolution dernier_resultat_lot = {0};
        const double debut_mesure = omp_get_wtime();
        for (int indice_lot = 0; indice_lot < taille_lot; ++indice_lot) {
            ResultatResolution resultat_courant = {0};
            erreur[0] = '\0';
            if (!resoudre_une_fois(&graphe, mode, nombre_fils, profondeur_taches, limite_k_presente, limite_k_demandee,
                            &resultat_courant, erreur, sizeof(erreur))) {
                fprintf(stderr, "Calcul: %s\n", erreur[0] ? erreur : "échec du solveur");
                liberer_resultat(&resultat_courant);
                liberer_resultat(&dernier_resultat_lot);
                liberer_resultat(&dernier_resultat);
                free(durees);
                liberer_graphe(&graphe);
                return 1;
            }
            liberer_resultat(&dernier_resultat_lot);
            dernier_resultat_lot = resultat_courant;
        }
        durees[indice] = (omp_get_wtime() - debut_mesure) / (double)taille_lot;
        liberer_resultat(&dernier_resultat);
        dernier_resultat = dernier_resultat_lot;
    }

    if (chemin_gantt != NULL && !ecrire_trace_apres_resolution(&graphe, dernier_resultat.nb_chromatique,
                                                        chemin_gantt, nombre_fils, erreur, sizeof(erreur))) {
        fprintf(stderr, "%s\n", erreur[0] ? erreur : "Échec de la journalisation Gantt.");
        liberer_resultat(&dernier_resultat);
        free(durees);
        liberer_graphe(&graphe);
        return 1;
    }

    if (sortie_json) {
        printf("{\"mode\":\"%s\",\"vertices\":%zu,\"edges\":%zu,", mode, graphe.nb_sommets, graphe.nb_aretes);
        if (limite_k_presente) {
            printf("\"k\":%d,\"colorable\":%s,", limite_k_demandee,
                   dernier_resultat.coloriable ? "true" : "false");
            if (dernier_resultat.coloriable) {
                printf("\"solution_valid\":%s,\"colors\":[",
                       coloration_valide(&graphe, dernier_resultat.couleurs, limite_k_demandee) ? "true" : "false");
            } else {
                printf("\"solution_valid\":null,\"colors\":null");
            }
        } else {
            printf("\"chromatic_number\":%d,\"solution_valid\":%s,\"colors\":[",
                   dernier_resultat.nb_chromatique,
                   coloration_valide(&graphe, dernier_resultat.couleurs, dernier_resultat.nb_chromatique) ? "true" : "false");
        }
        if (dernier_resultat.couleurs != NULL) {
            for (size_t indice = 0; indice < graphe.nb_sommets; ++indice) {
                printf("%s%d", indice == 0 ? "" : ",", dernier_resultat.couleurs[indice]);
            }
            printf("]");
        }
        printf(",\"seconds\":[");
        for (int indice = 0; indice < repetitions; ++indice) {
            printf("%s%.9f", indice == 0 ? "" : ",", durees[indice]);
        }
        printf("],\"threads\":%d,\"task_depth\":%d,\"batch\":%d}\n", nombre_fils, profondeur_taches, taille_lot);
    } else {
        if (limite_k_presente && !dernier_resultat.coloriable) {
            printf("Aucune coloration possible avec %d couleur%s.\n", limite_k_demandee,
                   limite_k_demandee > 1 ? "s" : "");
        } else if (dernier_resultat.couleurs == NULL || graphe.nb_sommets == 0) {
            puts("Coloration obtenue : graphe vide.");
        } else {
            printf("Coloration obtenue : ");
            for (size_t indice = 0; indice < graphe.nb_sommets; ++indice) {
                printf("%sv%zu=%d", indice == 0 ? "" : ", ", indice + 1, dernier_resultat.couleurs[indice]);
            }
            putchar('\n');
        }
        if (limite_k_presente) {
            if (dernier_resultat.coloriable) {
                printf("Nombre de couleurs utilisées : %d (test de décision pour K=%d).\n",
                       limite_k_demandee, limite_k_demandee);
            }
        } else if (strcmp(mode, "greedy-seq") == 0 || strcmp(mode, "greedy-omp") == 0) {
            printf("Nombre de couleurs utilisées : %d (coloration gloutonne).\n",
                   dernier_resultat.nb_chromatique);
            puts("Le nombre chromatique n'est pas certifié par la méthode gloutonne.");
        } else {
            printf("Nombre de couleurs utilisées : %d.\n", dernier_resultat.nb_chromatique);
            printf("Nombre chromatique χ(G) = %d.\n", dernier_resultat.nb_chromatique);
        }
        double duree_moyenne = 0.0;
        for (int indice = 0; indice < repetitions; ++indice) {
            duree_moyenne += durees[indice];
        }
        duree_moyenne /= (double)repetitions;
        printf("Temps d'exécution : %.6f s\n", duree_moyenne);
    }

    liberer_resultat(&dernier_resultat);
    free(durees);
    liberer_graphe(&graphe);
    return 0;
}
