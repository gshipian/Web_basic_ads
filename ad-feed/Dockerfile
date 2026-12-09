FROM maven:3.9-eclipse-temurin-17 AS build
WORKDIR /build
COPY backend/ .
RUN mvn -q clean package
FROM tomcat:10.1-jdk17-temurin
COPY --from=build /build/target/ROOT.war /usr/local/tomcat/webapps/ROOT.war
