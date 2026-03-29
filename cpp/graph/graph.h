// cpp/graph/graph.h

#ifndef GRAPH_H
#define GRAPH_H

#include <vector>
#include <utility>

class Graph
{
public:
    int vertices;

    // adjacency list
    std::vector<std::vector<std::pair<int, int>>> adjList;

    Graph(int v);

    void addEdge(int u, int v, int weight);
};

#endif