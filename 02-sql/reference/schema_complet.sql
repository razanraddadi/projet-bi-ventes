-- MariaDB dump 10.19  Distrib 10.4.32-MariaDB, for Win64 (AMD64)
--
-- Host: localhost    Database: dw_pfe
-- ------------------------------------------------------
-- Server version	10.4.32-MariaDB

/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!40101 SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS */;
/*!40101 SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION */;
/*!40101 SET NAMES utf8mb4 */;
/*!40103 SET @OLD_TIME_ZONE=@@TIME_ZONE */;
/*!40103 SET TIME_ZONE='+00:00' */;
/*!40014 SET @OLD_UNIQUE_CHECKS=@@UNIQUE_CHECKS, UNIQUE_CHECKS=0 */;
/*!40014 SET @OLD_FOREIGN_KEY_CHECKS=@@FOREIGN_KEY_CHECKS, FOREIGN_KEY_CHECKS=0 */;
/*!40101 SET @OLD_SQL_MODE=@@SQL_MODE, SQL_MODE='NO_AUTO_VALUE_ON_ZERO' */;
/*!40111 SET @OLD_SQL_NOTES=@@SQL_NOTES, SQL_NOTES=0 */;

--
-- Table structure for table `dimclients`
--

DROP TABLE IF EXISTS `dimclients`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8 */;
CREATE TABLE `dimclients` (
  `idpk` int(10) NOT NULL,
  `ID_Client` int(10) DEFAULT NULL,
  `Nom_Client` varchar(25) DEFAULT NULL,
  `Email` varchar(35) DEFAULT NULL,
  `Genre` varchar(5) DEFAULT NULL,
  `Ville` varchar(9) DEFAULT NULL,
  `Pays` varchar(6) DEFAULT NULL,
  `Age` int(10) DEFAULT NULL,
  `Date_Inscription` datetime DEFAULT NULL,
  `Duplicate_Nom_Email` varchar(5) DEFAULT NULL,
  `Date_Naissance_Format` datetime DEFAULT NULL,
  `genrehf` varchar(10) DEFAULT NULL,
  PRIMARY KEY (`idpk`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `dimgendre`
--

DROP TABLE IF EXISTS `dimgendre`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8 */;
CREATE TABLE `dimgendre` (
  `idsexe` int(10) NOT NULL,
  `genreHf` varchar(5) DEFAULT NULL,
  PRIMARY KEY (`idsexe`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `dimmag`
--

DROP TABLE IF EXISTS `dimmag`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8 */;
CREATE TABLE `dimmag` (
  `id` int(10) NOT NULL,
  `Nom_Magasin` varchar(14) DEFAULT NULL,
  `Ville` varchar(8) DEFAULT NULL,
  `Responsable` varchar(22) DEFAULT NULL,
  `Date_Ouverture` varchar(12) DEFAULT NULL,
  `Date_Ouverture_clean` varchar(12) DEFAULT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `dimproduits`
--

DROP TABLE IF EXISTS `dimproduits`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8 */;
CREATE TABLE `dimproduits` (
  `Produit_ID` varchar(4) DEFAULT NULL,
  `ID_pk` int(10) NOT NULL,
  `Nom_Produit` varchar(50) DEFAULT NULL,
  `Categorie` varchar(12) DEFAULT NULL,
  `Sous_Categorie` varchar(15) DEFAULT NULL,
  `Marque` varchar(50) DEFAULT NULL,
  `Prix` varchar(7) DEFAULT NULL,
  `Devise` varchar(3) DEFAULT NULL,
  `Date_Lancement` varchar(12) DEFAULT NULL,
  PRIMARY KEY (`ID_pk`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `dimtime`
--

DROP TABLE IF EXISTS `dimtime`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8 */;
CREATE TABLE `dimtime` (
  `date` date DEFAULT NULL,
  `id_date` int(10) NOT NULL,
  PRIMARY KEY (`id_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `dimventes`
--

DROP TABLE IF EXISTS `dimventes`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8 */;
CREATE TABLE `dimventes` (
  `id` int(10) NOT NULL,
  `Id_Vente` varchar(5) DEFAULT NULL,
  `Date_Vente` varchar(10) DEFAULT NULL,
  `Nom_Magasin` varchar(14) DEFAULT NULL,
  `Client_Id` varchar(4) DEFAULT NULL,
  `Produit_ID` varchar(4) DEFAULT NULL,
  `Quantite` int(10) DEFAULT NULL,
  `Remise` float(4,3) DEFAULT NULL,
  `Date_Propre` datetime DEFAULT NULL,
  `Est_Jour_Ferie` int(10) DEFAULT NULL,
  `Zone` char(1) DEFAULT NULL,
  `Est_Vacances` int(10) DEFAULT NULL,
  `Ville` varchar(8) DEFAULT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `facttab`
--

DROP TABLE IF EXISTS `facttab`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8 */;
CREATE TABLE `facttab` (
  `Produit_FK` varchar(4) DEFAULT NULL,
  `Client_FK` int(10) DEFAULT NULL,
  `Magasin_FK` int(10) NOT NULL,
  `Date_FK` int(10) DEFAULT NULL,
  `Quantite` int(2) DEFAULT NULL,
  `Remise` float(4,3) DEFAULT NULL,
  `Est_Jour_Ferie` int(1) DEFAULT NULL,
  `Zone` char(1) DEFAULT NULL,
  `Est_Vacances` int(1) DEFAULT NULL,
  `Ville` varchar(8) DEFAULT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping routines for database 'dw_pfe'
--
/*!40103 SET TIME_ZONE=@OLD_TIME_ZONE */;

/*!40101 SET SQL_MODE=@OLD_SQL_MODE */;
/*!40014 SET FOREIGN_KEY_CHECKS=@OLD_FOREIGN_KEY_CHECKS */;
/*!40014 SET UNIQUE_CHECKS=@OLD_UNIQUE_CHECKS */;
/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
/*!40111 SET SQL_NOTES=@OLD_SQL_NOTES */;

-- Dump completed on 2026-08-13 11:40:05
