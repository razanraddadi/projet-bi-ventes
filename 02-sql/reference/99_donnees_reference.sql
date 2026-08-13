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
/*!40014 SET @OLD_FOREIGN_KEY_CHECKS=@@FOREIGN_KEY_CHECKS, FOREIGN_KEY_CHECKS=0 */;
/*!40101 SET @OLD_SQL_MODE=@@SQL_MODE, SQL_MODE='NO_AUTO_VALUE_ON_ZERO' */;
/*!40111 SET @OLD_SQL_NOTES=@@SQL_NOTES, SQL_NOTES=0 */;

--
-- Dumping data for table `dimmag`
--

LOCK TABLES `dimmag` WRITE;
/*!40000 ALTER TABLE `dimmag` DISABLE KEYS */;
INSERT INTO `dimmag` VALUES (1,'TechStore','Lyon','Alexandre Traore','2015-07-17','17/07/2015'),(2,'Maison Plus','Nice','Frédéric Joly-Gallet','09/08/2012','09/08/2012'),(3,'Mode Avenue','Toulouse','Aurore Maury-Briand','28/05/2011','28/05/2011'),(4,'ElectroCity','Lyon','Benjamin Carpentier','2014-10-27','27/10/2014'),(5,'Univers Maison','Lille','Alexandrie de la Auger','Dec 02, 2021','02/12/2021'),(6,'Côté Déco','Paris','Paulette Vasseur-Pons','2020-11-20','20/11/2020'),(7,'SportZone','Lyon','Adrien-Édouard Rocher','20/01/2018','20/01/2018'),(8,'Le Marché','Toulouse','Laurence Meyer','2014-07-11','11/07/2014'),(9,'SuperPrix','Bordeaux','Caroline Morin','29/04/2017','29/04/2017'),(10,'Mobilia','Bordeaux','Joseph Barre','Feb 18, 2021','18/02/2021');
/*!40000 ALTER TABLE `dimmag` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Dumping data for table `dimgendre`
--

LOCK TABLES `dimgendre` WRITE;
/*!40000 ALTER TABLE `dimgendre` DISABLE KEYS */;
INSERT INTO `dimgendre` VALUES (1,'F'),(8,'H');
/*!40000 ALTER TABLE `dimgendre` ENABLE KEYS */;
UNLOCK TABLES;
/*!40103 SET TIME_ZONE=@OLD_TIME_ZONE */;

/*!40101 SET SQL_MODE=@OLD_SQL_MODE */;
/*!40014 SET FOREIGN_KEY_CHECKS=@OLD_FOREIGN_KEY_CHECKS */;
/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
/*!40111 SET SQL_NOTES=@OLD_SQL_NOTES */;

-- Dump completed on 2026-08-13 11:40:05
